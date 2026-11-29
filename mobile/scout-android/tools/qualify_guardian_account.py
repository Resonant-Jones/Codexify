"""Run the Android account transcript proof against disposable local Guardian services."""

import argparse
import base64
import os
import re
import secrets
import socket
import ssl
import subprocess
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from qualify_cold_process import APP, PACKAGE, RUNNER, adb, require

ROOT = APP.parents[2]
CASE = f"{PACKAGE}.ScoutGuardianAccountDeviceTest#savesAndReopensAnAccountOwnedTranscriptAgainstGuardian"
DOCUMENT_CASE = f"{PACKAGE}.ScoutGuardianAccountDeviceTest#readsTheOwnedDocumentFromLibraryAndThreadInspector"
GALLERY_CASE = f"{PACKAGE}.ScoutGuardianAccountDeviceTest#displaysAnOwnedGalleryThumbnailAndRetriesItsPreviewAgainstGuardian"
GENERATED_GALLERY_CASE = f"{PACKAGE}.ScoutGuardianAccountDeviceTest#displaysAGeneratedGalleryImageThroughScopedGuardianReads"
MANAGEMENT_CASE = f"{PACKAGE}.ScoutGuardianAccountDeviceTest#managesOwnedProjectsAndThreadTitlesThroughGuardian"
SHORTCUT_CASE = f"{PACKAGE}.ScoutGuardianAccountDeviceTest#confirmsGuardianThreadShortcutsWithTheAndroidDeviceCredential"
GUARDIAN = """
import socket
import sys
import uvicorn

if sys.argv[4:] == ["generated-gallery"]:
    from io import BytesIO
    from PIL import Image
    from guardian.image_gen.providers.local import LocalImageGen

    def generate_fixture(self, prompt, model=None, **kwargs):
        if prompt != "Scout generated Gallery fixture" or model != "scout-fixture":
            raise ValueError("Unexpected request to the disposable image provider")
        output = BytesIO()
        with Image.new("RGB", (1280, 768), (255, 0, 255)) as image:
            image.save(output, format="PNG")
        return output.getvalue()

    LocalImageGen.generate = generate_fixture

listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM, fileno=int(sys.argv[1]))
config = uvicorn.Config("guardian.guardian_api:app", ssl_certfile=sys.argv[2],
                        ssl_keyfile=sys.argv[3], access_log=False)
uvicorn.Server(config).run(sockets=[listener])
"""


def docker(*args, env=None):
    return subprocess.run(
        ["docker", *args],
        env=env,
        text=True,
        capture_output=True,
        check=True,
        timeout=25,
    ).stdout.strip()


def wait_until_ready(check, name):
    deadline = time.monotonic() + 55
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(0.25)
    raise RuntimeError(f"{name} did not become ready")


def loopback_port(container, internal_port):
    address = docker("port", container, f"{internal_port}/tcp")
    host, port = address.rsplit(":", 1)
    require(host == "127.0.0.1", "Test infrastructure must bind to loopback")
    return int(port)


def data_services(cleanup, password):
    network = docker("network", "create", f"scout-android-proof-{secrets.token_hex(6)}")
    cleanup.callback(docker, "network", "rm", network)
    common = ("run", "-d", "--rm", "--pull=never", "--network", network)
    pg = docker(
        *common,
        "--tmpfs",
        "/var/lib/postgresql/data",
        "-p",
        "127.0.0.1::5432",
        "-e",
        "POSTGRES_USER=scout",
        "-e",
        "POSTGRES_DB=scout",
        "-e",
        "POSTGRES_PASSWORD",
        "postgres:15",
        env={**os.environ, "POSTGRES_PASSWORD": password},
    )
    cleanup.callback(docker, "stop", pg)
    redis = docker(
        *common,
        "--tmpfs",
        "/data",
        "-p",
        "127.0.0.1::6379",
        "redis:7-alpine",
        "redis-server",
        "--save",
        "",
        "--appendonly",
        "no",
    )
    cleanup.callback(docker, "stop", redis)

    def postgres_ready():
        result = subprocess.run(
            [
                "docker",
                "exec",
                pg,
                "pg_isready",
                "-q",
                "-h",
                "127.0.0.1",
                "-U",
                "scout",
                "-d",
                "scout",
            ],
            capture_output=True,
            timeout=5,
        )
        return result.returncode == 0

    def redis_ready():
        return docker("exec", redis, "redis-cli", "ping") == "PONG"

    wait_until_ready(postgres_ready, "PostgreSQL")
    wait_until_ready(redis_ready, "Redis")
    return pg, loopback_port(pg, 5432), loopback_port(redis, 6379)


def guardian_environment(scratch, db_port, redis_port, password):
    return {
        "HOME": str(scratch),
        "TMPDIR": str(scratch),
        "PATH": os.environ.get("PATH", os.defpath),
        "PYTHONPATH": str(ROOT),
        "PYTHONDONTWRITEBYTECODE": "1",
        "DATABASE_URL": f"postgresql://scout:{password}@127.0.0.1:{db_port}/scout",
        "GUARDIAN_DATABASE_URL": f"postgresql+psycopg://scout:{password}@127.0.0.1:{db_port}/scout",
        "REDIS_URL": f"redis://127.0.0.1:{redis_port}/0",
        "PGHOST": "127.0.0.1",
        "PGPORT": str(db_port),
        "PGUSER": "scout",
        "PGPASSWORD": password,
        "PGDATABASE": "scout",
        "STORAGE_BASE_PATH": str(scratch / "media"),
        "IMPORT_STAGING_BASE_PATH": str(scratch / "imports"),
        "CODEXIFY_DISABLE_DOTENV": "1",
        "PYTHON_DOTENV_DISABLED": "1",
        "GUARDIAN_API_KEY": secrets.token_hex(24),
        "GUARDIAN_SESSION_SECRET": secrets.token_hex(40),
        "GUARDIAN_AUTH_MODE": "remote",
        "CODEXIFY_MULTI_USER_ENABLED": "true",
        "CODEXIFY_SKIP_STARTUP_SEEDING": "1",
        "CODEXIFY_CONFIG_SOURCE": "core",
        "GUARDIAN_PROVIDER": "local",
        "GUARDIAN_CHAT_PROVIDER": "local",
        "LLM_PROVIDER": "local",
        "LOCAL_BASE_URL": "http://127.0.0.1:9/v1",
        "LOCAL_API_KEY": "fixture-unused",
        "CODEXIFY_LOCAL_LLM_BASE_URL": "http://127.0.0.1:9",
        "CODEXIFY_ENABLE_GRAPH_WRITES": "false",
        "CODEXIFY_GRAPH_BACKEND": "noop",
        "ENABLE_BLIP_MODEL": "false",
        "ENABLE_CONNECTOR_WORKER": "false",
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "TOKENIZERS_PARALLELISM": "false",
        "HTTP_PROXY": "http://127.0.0.1:9",
        "HTTPS_PROXY": "http://127.0.0.1:9",
        "NO_PROXY": "127.0.0.1,localhost",
    }


def launch_guardian(cleanup, python, scratch, env, *, generated_gallery=False):
    key, cert = scratch / "key.pem", scratch / "cert.pem"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "ec",
            "-pkeyopt",
            "ec_paramgen_curve:P-256",
            "-nodes",
            "-keyout",
            key,
            "-out",
            cert,
            "-days",
            "1",
            "-subj",
            "/CN=Scout local Guardian",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
        ],
        check=True,
        capture_output=True,
        timeout=15,
    )
    with socket.socket() as listener, (scratch / "guardian.log").open("w") as log:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        command = [python, "-c", GUARDIAN, str(listener.fileno()), cert, key]
        if generated_gallery:
            command.append("generated-gallery")
            env = {
                **env,
                "IMAGE_GEN_PROVIDER": "local",
                "CODEXIFY_ENABLE_MEDIA_GENERATION_ROUTES": "1",
            }
        process = subprocess.Popen(
            command,
            cwd=scratch,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            pass_fds=(listener.fileno(),),
        )

    def stop():
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)

    cleanup.callback(stop)
    tls = ssl.create_default_context(cafile=cert)

    def guardian_ready():
        require(process.poll() is None, "Guardian exited during startup")
        try:
            with urlopen(
                f"https://127.0.0.1:{port}/api/chat/threads", context=tls, timeout=2
            ):
                raise RuntimeError(
                    "Guardian's anonymous thread list unexpectedly succeeded"
                )
        except HTTPError as exc:
            with exc:
                require(exc.code == 401, f"Unexpected readiness response: {exc.code}")
            return True
        except (URLError, TimeoutError):
            return False

    wait_until_ready(guardian_ready, "Guardian")
    return port, base64.b64encode(ssl.PEM_cert_to_DER_cert(cert.read_text())).decode()


def run_device(
    base,
    cleanup,
    port,
    certificate,
    *,
    document=False,
    gallery=False,
    generated_gallery=False,
    management=False,
    shortcut_pin=None,
):
    android_port = adb(base, "reverse", "tcp:0", f"tcp:{port}")
    require(android_port.isdecimal(), "adb reverse did not allocate an emulator port")
    cleanup.callback(adb, base, "reverse", "--remove", f"tcp:{android_port}")
    if shortcut_pin is not None:
        case = SHORTCUT_CASE
        extra = (
            "-r",
            "-e",
            "scout_guardian_shortcuts",
            "true",
            "-e",
            "scout_shortcut_pin",
            shortcut_pin,
        )
    elif document:
        case = DOCUMENT_CASE
        extra = ("-r", "-e", "scout_guardian_document", "true")
    elif gallery:
        case = GALLERY_CASE
        extra = ("-r", "-e", "scout_guardian_gallery", "true")
    elif generated_gallery:
        case = GENERATED_GALLERY_CASE
        extra = ("-r", "-e", "scout_guardian_generated_gallery", "true")
    elif management:
        case = MANAGEMENT_CASE
        extra = ("-r", "-e", "scout_guardian_management", "true")
    else:
        case, extra = CASE, ()
    output = adb(
        base,
        "shell",
        "am",
        "instrument",
        "-w",
        *extra,
        "-e",
        "class",
        case,
        "-e",
        "scout_guardian_port",
        android_port,
        "-e",
        "scout_guardian_certificate",
        certificate,
        RUNNER,
        timeout=80,
    )
    print(output, flush=True)
    require(
        "OK (1 test)" in output and case.split("#")[0] in output,
        "The Android Guardian case did not pass",
    )
    if shortcut_pin is not None:
        require(
            re.search(
                r"^INSTRUMENTATION_STATUS: scout_shortcut_launcher=create-cancel,list,create$",
                output,
                re.MULTILINE,
            ),
            "The three Launcher3 actions were not verified",
        )
    return output


def verify_postgres(pg):
    def query(sql):
        return docker(
            "exec",
            pg,
            "psql",
            "-U",
            "scout",
            "-d",
            "scout",
            "-v",
            "ON_ERROR_STOP=1",
            "-Atc",
            sql,
        )

    owners = query("""
        SELECT t.id, m.id, t.user_id LIKE 'scout-android-a-%', t.user_id = m.user_id, m.role
        FROM chat_threads t JOIN chat_messages m ON m.thread_id = t.id
        WHERE t.title = 'Android fixture draft'
        ORDER BY m.id;
    """)
    columns = owners.split("|")
    require(
        len(columns) == 5
        and all(value.isdecimal() for value in columns[:2])
        and columns[2:] == ["t", "t", "user"],
        "Unexpected durable thread, message or account scope",
    )
    require(
        query("SELECT count(*) FROM users WHERE id LIKE 'scout-android-%';") == "2",
        "Fixture accounts differ",
    )
    require(
        query("SELECT count(*) FROM chat_completion_attempts;") == "0",
        "Unexpected completion attempt",
    )
    print(
        f"PostgreSQL confirmed thread {columns[0]} and its single user message {columns[1]} "
        "belong to the sending account; zero completion attempts"
    )


def verify_document(pg, output):
    match = re.search(
        r"^INSTRUMENTATION_STATUS: scout_document_identity=(\d+),(\d+),([0-9a-f-]{36})$",
        output,
        re.MULTILINE,
    )
    require(match, "Missing canonical device document identity")
    project, thread, document = match.groups()
    ownership = docker(
        "exec",
        pg,
        "psql",
        "-U",
        "scout",
        "-d",
        "scout",
        "-v",
        "ON_ERROR_STOP=1",
        "-Atc",
        """
        SELECT p.id, t.id, d.id, l.relation,
               p.user_id = t.user_id AND t.user_id = d.user_id AND d.user_id LIKE 'scout-android-document-owner-%',
               d.thread_id = t.id AND d.project_id = p.id,
               length(d.parsed_text) > 8192 AND d.parsed_text LIKE 'Scout document preview begins.%'
                    AND d.parsed_text LIKE '%Scout document continuation.',
               (SELECT count(*) FROM uploaded_documents),
               (SELECT count(*) FROM chat_completion_attempts)
          FROM uploaded_documents d
          JOIN thread_documents l ON l.document_id = d.id
          JOIN chat_threads t ON t.id = l.thread_id
          JOIN projects p ON p.id = t.project_id
         WHERE d.filename = 'Scout fixture guide.txt'
           AND t.title = 'Scout linked document thread'
           AND p.name = 'Scout document fixture project';
    """,
    )
    require(
        ownership.split("|")
        == [project, thread, document, "attached", "t", "t", "t", "1", "0"],
        "PostgreSQL document identity, attachment or owner differs from Android",
    )
    print(
        f"PostgreSQL matched document {document}, project {project}, and thread {thread} to one account, "
        "with one attachment and zero completion attempts",
        flush=True,
    )


def verify_gallery(pg, output):
    match = re.search(
        r"^INSTRUMENTATION_STATUS: scout_gallery_identity=(\d+),(\d+),([0-9a-f-]{36})$",
        output,
        re.MULTILINE,
    )
    require(match, "Missing canonical Gallery image identity")
    project, thread, image = match.groups()
    ownership = docker(
        "exec",
        pg,
        "psql",
        "-U",
        "scout",
        "-d",
        "scout",
        "-v",
        "ON_ERROR_STOP=1",
        "-Atc",
        """
        SELECT p.id, t.id, i.id,
               p.user_id = t.user_id AND t.user_id = i.user_id AND i.user_id = a.user_id
                   AND i.user_id LIKE 'scout-android-gallery-owner-%',
               i.project_id = p.id AND a.project_id = p.id AND a.thread_id = t.id,
               a.media_kind = 'image' AND a.provenance = 'uploaded' AND a.mime_type = 'image/jpeg'
                   AND a.src_url = i.src_url AND length(a.content_hash) = 64,
               (SELECT count(*) FROM uploaded_images),
               (SELECT count(*) FROM chat_completion_attempts)
          FROM uploaded_images i
          JOIN media_assets a ON a.id = i.asset_id
          JOIN chat_threads t ON t.id = i.thread_id
          JOIN projects p ON p.id = t.project_id
         WHERE i.filename = 'Scout gallery fixture.jpg';
    """,
    )
    require(
        ownership.split("|") == [project, thread, image, "t", "t", "t", "1", "0"],
        "PostgreSQL image, canonical asset or ownership differs from Android",
    )
    print(
        f"PostgreSQL matched uploaded image {image}, its canonical asset and thread {thread} to the owner.",
        flush=True,
    )


def verify_management(pg, output):
    match = re.search(
        r"^INSTRUMENTATION_STATUS: scout_management_identity=(\d+),(\d+),(\d+),(\d+),(\d+)$",
        output,
        re.MULTILINE,
    )
    require(match, "Missing canonical project, thread and message identities")
    project, thread, message, reference, reference_thread = match.groups()
    actual = docker(
        "exec",
        pg,
        "psql",
        "-U",
        "scout",
        "-d",
        "scout",
        "-v",
        "ON_ERROR_STOP=1",
        "-Atc",
        """
        SELECT p.id, t.id, m.id, t.title, m.content, m.role,
               p.user_id = t.user_id AND t.user_id = m.user_id AND p.user_id LIKE 'scout-android-management-owner-%',
               (SELECT count(*) FROM projects WHERE user_id = p.user_id),
               (SELECT count(*) FROM chat_threads),
               (SELECT count(*) FROM chat_messages),
               (SELECT count(*) FROM chat_completion_attempts)
          FROM projects p
          JOIN chat_threads t ON t.project_id = p.id
          JOIN chat_messages m ON m.thread_id = t.id
         WHERE p.name IN ('Scout management cabinet', 'Scout reference drawer')
         ORDER BY p.name;
    """,
    ).splitlines()
    require(
        len(actual) == 2, "Expected one thread and one message in each fixture project"
    )
    created, seeded = (row.split("|") for row in actual)
    require(
        created
        == [
            project,
            thread,
            message,
            "Scout revised ledger",
            "Scout management first message",
            "user",
            "t",
            "2",
            "2",
            "2",
            "0",
        ],
        "The UI-created project, renamed thread or owner differs in PostgreSQL",
    )
    require(
        seeded[:2] == [reference, reference_thread]
        and seeded[2].isdecimal()
        and seeded[3:]
        == [
            "Scout reference thread",
            "Scout reference thread",
            "user",
            "t",
            "2",
            "2",
            "2",
            "0",
        ],
        "The separate reference project or thread changed",
    )
    print(
        f"PostgreSQL matched project {project}, renamed thread {thread}, and original user row {message}.",
        flush=True,
    )


def verify_generated_gallery(pg, output):
    match = re.search(
        r"^INSTRUMENTATION_STATUS: scout_generated_gallery_identity=(\d+),(\d+),([0-9a-f-]{36})$",
        output,
        re.MULTILINE,
    )
    require(match, "Missing canonical device generated-image identity")
    project, thread, image = match.groups()
    ownership = docker(
        "exec",
        pg,
        "psql",
        "-U",
        "scout",
        "-d",
        "scout",
        "-v",
        "ON_ERROR_STOP=1",
        "-Atc",
        """
        SELECT p.id, t.id, i.id,
               p.user_id = t.user_id AND t.user_id = i.user_id AND i.user_id = a.user_id
                   AND i.user_id LIKE 'scout-android-generated-owner-%',
               i.project_id = p.id AND a.project_id = p.id AND a.thread_id = t.id,
               a.media_kind = 'image' AND a.provenance = 'generated' AND a.source_tag = 'generated'
                   AND a.mime_type = 'image/png' AND a.src_url = i.src_url
                   AND a.src_url LIKE '/media/generated_images/%' AND length(a.content_hash) = 64,
               (SELECT count(*) FROM generated_images),
               (SELECT count(*) FROM uploaded_images),
               (SELECT count(*) FROM chat_completion_attempts)
          FROM generated_images i
          JOIN media_assets a ON a.id = i.asset_id
          JOIN chat_threads t ON t.id = i.thread_id
          JOIN projects p ON p.id = t.project_id
         WHERE i.prompt = 'Scout generated Gallery fixture' AND i.model = 'scout-fixture';
    """,
    )
    require(
        ownership.split("|") == [project, thread, image, "t", "t", "t", "1", "0", "0"],
        "PostgreSQL generated image, canonical asset or ownership differs from Android",
    )
    print(
        f"PostgreSQL matched generated image {image}, canonical provenance and owner of thread {thread}.",
        flush=True,
    )


def install_shortcut_pin(base, cleanup):
    pin = str(100000 + secrets.randbelow(900000))
    status = adb(base, "shell", "locksettings", "set-pin", pin, check=False)
    require(
        status.startswith("Pin set to "),
        "The proof AVD rejected the temporary test PIN",
    )

    def clear_pin():
        result = adb(base, "shell", "locksettings", "clear", "--old", pin)
        require(
            result == "Lock credential cleared",
            "The proof AVD did not clear the temporary test PIN",
        )

    cleanup.callback(clear_pin)
    return pin


def verify_shortcuts(pg):
    row = docker(
        "exec",
        pg,
        "psql",
        "-U",
        "scout",
        "-d",
        "scout",
        "-v",
        "ON_ERROR_STOP=1",
        "-Atc",
        """
        SELECT created.id, created.user_id = seed.user_id,
               created.user_id LIKE 'scout-android-shortcut-owner-%',
               (SELECT count(*) FROM chat_messages m WHERE m.thread_id = created.id),
               (SELECT count(*) FROM chat_threads),
               (SELECT count(*) FROM chat_threads WHERE title = 'Cancelled shortcut draft'),
               (SELECT count(*) FROM chat_completion_attempts)
          FROM chat_threads created CROSS JOIN chat_threads seed
         WHERE created.title = 'Confirmed shortcut draft' AND seed.title = 'Owned shortcut seed';
    """,
    ).split("|")
    require(
        len(row) == 7
        and row[0].isdecimal()
        and row[1:] == ["t", "t", "0", "3", "0", "0"],
        "Unexpected shortcut thread, transcript, owner or completion count",
    )
    print(
        f"PostgreSQL confirmed one new empty account-owned thread {row[0]}, "
        "zero cancelled writes and zero completions",
        flush=True,
    )


def migrate_database(python, scratch, env, pg):
    with (scratch / "alembic.log").open("w") as log:
        subprocess.run(
            [
                python,
                "-m",
                "alembic",
                "-c",
                ROOT / "backend/alembic.ini",
                "upgrade",
                "head",
            ],
            cwd=scratch,
            env=env,
            check=True,
            timeout=90,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    head = docker(
        "exec",
        pg,
        "psql",
        "-U",
        "scout",
        "-d",
        "scout",
        "-Atc",
        "SELECT version_num FROM alembic_version;",
    )
    require(re.fullmatch(r"[0-9a-f]+", head), "Expected one migration head")
    print(f"Guardian scratch database Alembic head {head}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--python",
        required=True,
        help="Python executable with the existing Guardian dependencies",
    )
    parser.add_argument("--adb", default="adb")
    parser.add_argument(
        "--serial", required=True, help="Serial of a dedicated emulator"
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--document",
        action="store_true",
        help="Qualify Library and linked document navigation",
    )
    modes.add_argument(
        "--gallery",
        action="store_true",
        help="Qualify authenticated Gallery thumbnails and image preview retry",
    )
    modes.add_argument(
        "--generated-gallery",
        action="store_true",
        help="Qualify a generated image from scratch Guardian",
    )
    modes.add_argument(
        "--management",
        action="store_true",
        help="Qualify project creation and thread rename through Scout",
    )
    modes.add_argument(
        "--shortcuts",
        action="store_true",
        help="Qualify shortcuts on the read-only Scout render AVD",
    )
    args = parser.parse_args()
    require(
        re.fullmatch(r"emulator-\d+", args.serial),
        "This proof only runs on an explicit emulator",
    )
    python = str(Path(args.python).expanduser().absolute())
    base = [args.adb, "-s", args.serial]
    require(adb(base, "get-state") == "device", "Emulator is unavailable")
    if args.shortcuts:
        name = adb(base, "emu", "avd", "name").splitlines()
        require(
            name and name[0] == "scout-api35-render-proof",
            "Use the dedicated Scout render proof AVD in read-only mode",
        )
    adb(base, "install", "-r", str(APP / "build/outputs/apk/debug/app-debug.apk"))
    adb(
        base,
        "install",
        "-r",
        "-t",
        str(APP / "build/outputs/apk/androidTest/debug/app-debug-androidTest.apk"),
    )

    with (
        tempfile.TemporaryDirectory(prefix="scout-guardian-account-") as directory,
        ExitStack() as cleanup,
    ):
        scratch = Path(directory)
        password = secrets.token_hex(20)
        pg, db_port, redis_port = data_services(cleanup, password)
        env = guardian_environment(scratch, db_port, redis_port, password)
        migrate_database(python, scratch, env, pg)
        port, certificate = launch_guardian(
            cleanup, python, scratch, env, generated_gallery=args.generated_gallery
        )
        pin = install_shortcut_pin(base, cleanup) if args.shortcuts else None
        output = run_device(
            base,
            cleanup,
            port,
            certificate,
            document=args.document,
            gallery=args.gallery,
            generated_gallery=args.generated_gallery,
            management=args.management,
            shortcut_pin=pin,
        )
        if args.document:
            verify_document(pg, output)
        elif args.gallery:
            verify_gallery(pg, output)
        elif args.generated_gallery:
            verify_generated_gallery(pg, output)
        elif args.management:
            verify_management(pg, output)
        elif args.shortcuts:
            verify_shortcuts(pg)
        else:
            verify_postgres(pg)
    print("Removed test infrastructure and its loopback mapping")


if __name__ == "__main__":
    main()
