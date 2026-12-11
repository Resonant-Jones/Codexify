"""Guardian read and browser proof with governed acquisition and clean v12 restore."""

import os
import socket
import subprocess
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import psycopg
import pytest
import uvicorn
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from guardian.connections.notion import credentials
from guardian.core.pgdb import PgDB
from guardian.core.storage import StorageManager
from guardian.routes import media, projects
from guardian.services import structured_content_ingestion as ingestion
from guardian.services.account_export import build_account_export_zip
from guardian.services.account_restore import AccountRestoreService
from tests.command_bus.test_structured_import_dispatch import (
    _run_dispatch,
    admit,
    authority_env,  # noqa: F401
)
from tests.connections import test_notion_attachment_acquisition as binary
from tests.connections import test_notion_structured_acquisition as source
from tests.migration.test_persona_profile_manifest_binding_migration import (
    temporary_postgres,  # noqa: F401
)
from tests.services.test_account_export_restore_structured_content_postgres import (
    _admin_url,
    _database_url,
)


def fixture_source():
    replies = source.scripts()

    def runs(label, **marks):
        return [{"type": "text", "text": {"content": label}, "annotations": marks}]

    def prop(kind, key, value):
        return {"id": key, "type": kind, kind: value}

    for key, title in [
        (source.ROOT, "Expedition journal"),
        (source.CHILD, "Field notes"),
    ]:
        replies["GET", f"/pages/{key}", None]["properties"]["Title"] = prop(
            "title", "t", runs(title)
        )
    replies["GET", f"/databases/{source.DB}", None]["title"] = runs("Survey log")
    schema = replies["GET", f"/data_sources/{source.SCHEMA}", None]["properties"]
    row = replies["POST", f"/data_sources/{source.SCHEMA}/query", None]["results"][0]
    for name, kind, value in [
        ("Station", "title", runs("North ridge")),
        ("Count", "number", 0),
        ("Visited", "checkbox", False),
        ("Score", "formula", {"type": "number", "number": 7}),
    ]:
        schema[name] = prop(kind, name, {})
        row["properties"][name] = prop(kind, name, value)
    second = str(UUID(int=808))
    replies["POST", f"/data_sources/{source.SCHEMA}/query", None]["results"].append(
        source.page(
            second,
            parent={"type": "data_source_id", "data_source_id": source.SCHEMA},
            properties={
                "Station": prop("title", "Station", runs("South ridge")),
                "Count": prop("number", "Count", None),
                "Visited": prop("checkbox", "Visited", True),
                "Links": prop("relation", "r%3A", []),
            },
        )
    )
    replies["GET", f"/blocks/{second}/children", None] = source.batch(
        [
            source.block(
                str(UUID(int=809)),
                "paragraph",
                {"rich_text": runs("Southern transect")},
            )
        ]
    )

    def block(i, kind, **attrs):
        return source.block(
            str(UUID(int=i)), kind, attrs, last_edited_time=source.STAMP
        )

    children = replies["GET", f"/blocks/{source.ROOT}/children", None]["results"]
    children[:0] = [
        block(800, "heading_2", rich_text=runs("April survey")),
        block(
            801,
            "paragraph",
            rich_text=runs("Observations ", bold=True)
            + runs("from the highlands.", italic=True),
        ),
        block(802, "bulleted_list_item", rich_text=runs("Collect samples")),
    ]
    children[2]["has_children"] = True
    replies["GET", f"/blocks/{children[2]['id']}/children", None] = source.batch(
        [block(803, "to_do", rich_text=runs("Label specimens"), checked=True)]
    )
    children.append(block(804, "embed", url="https://example.invalid/hidden"))
    for i, name in enumerate(["Field guide.pdf", "Reference copy.pdf"]):
        children.append(
            block(
                900 + i,
                "file",
                **binary.descriptor(name),
                caption=runs(f"Edition {i+1}"),
            )
        )
    children.append(
        block(
            902,
            "file",
            name="Map.pdf",
            type="external",
            external={"url": "https://example.invalid/map.pdf"},
        )
    )
    replies["GET", f"/blocks/{source.TABLE}/children", None]["results"][0]["table_row"][
        "cells"
    ] = [runs("Basalt")]
    replies["GET", f"/blocks/{source.CHILD}/children", None]["results"].append(
        block(
            906,
            "code",
            language="html",
            rich_text=runs("<script>throw Error('untrusted')</script>"),
        )
    )
    return replies


def browser(app, output):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        worker = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        worker.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(0.025)
            assert server.started
            subprocess.run(
                ["node", "e2e/structuredDocument.mjs", str(output)],
                cwd="frontend/src",
                env={
                    **os.environ,
                    "VITE_PROXY_TARGET": f"http://127.0.0.1:{sock.getsockname()[1]}",
                    "VITE_GUARDIAN_DEV_API_KEY": "test-key",
                },
                check=True,
                timeout=150,
            )
        finally:
            server.should_exit = True
            worker.join(5)


def check_workspace(monkeypatch, db, storage, engine, label):
    app = FastAPI()
    app.include_router(media.router, prefix="/api/media")
    app.include_router(projects.api_router)
    app.include_router(projects.router)
    monkeypatch.setattr(
        projects, "chatlog_db", PgDB(engine.url.render_as_string(hide_password=False))
    )
    monkeypatch.setattr(media, "_get_db", lambda: db)
    monkeypatch.setattr(media, "storage", storage)
    client = TestClient(app, headers={"X-API-Key": "test-key"})
    listing = client.get("/api/media/document-artifacts?project_id=1")
    assert listing.status_code == 200, listing.text
    docs = {d["title"]: d for d in listing.json()["documents"]}
    assert "ordinary.txt" in docs
    root = docs["Expedition journal"]
    assert not root["src_url"]

    def path(title):
        return "/api/media/documents/" + docs[title]["id"] + "/structured"

    url = path(root["title"])
    response = client.get(url)
    assert response.status_code == 200, response.text
    for hidden in (
        "example.invalid",
        "source_id",
        "asset_id",
        "staging",
        "a-key",
        "admission",
        binary.URL,
    ):
        assert hidden not in response.text
    blocks = response.json()["blocks"]
    assert blocks[2]["children"][0]["checked"]
    assert blocks[3]["target"]["id"] == docs["Field notes"]["id"]
    files = [b["asset"] for b in blocks if b["asset"]]
    assert [f["state"] for f in files] == ["verified", "verified", "policy_excluded"]
    assert files[0]["key"] != files[1]["key"]
    assert [item["caption"][0]["text"] for item in files[:2]] == [
        "Edition 1",
        "Edition 2",
    ]
    assert response.headers["cache-control"] == "private, no-store"
    assert client.get(url + "?offset=-1").status_code == 422

    def download(item):
        return url + "/attachments/" + item["key"]

    for item in files[:2]:
        assert client.get(download(item)).content == binary.PDF
    assert client.get(download(files[-1])).status_code == 404
    assert (
        client.get(path("Field notes") + "/attachments/" + files[0]["key"]).status_code
        == 404
    )
    table = client.get(path("Survey log")).json()["tables"][0]
    record = table["records"][0]
    assert record["page"]["id"] == docs["North ridge"]["id"]
    assert table["total"] == 2
    assert table["records"][1]["page"]["id"] == docs["South ridge"]["id"]
    assert table["records"][1]["cells"][-1]["kind"] == "unavailable"
    assert record["cells"][-1]["value"] == 7
    assert record["cells"][0]["links"][1] is None
    assert (
        client.get(path("Survey log") + "?offset=25").json()["tables"][0]["records"]
        == []
    )
    if output := os.environ.get("G4_BROWSER_OUTPUT"):
        browser(app, Path(output) / label)

    def denied():
        assert client.get(url).status_code == 404
        assert client.get(download(files[0])).status_code == 404

    monkeypatch.setenv("CODEXIFY_SINGLE_USER_ID", "b")
    denied()
    assert root["id"] not in client.get("/api/media/document-artifacts").text
    monkeypatch.setenv("CODEXIFY_SINGLE_USER_ID", "a")
    for change, undo in [
        (
            """description='{"__codexify_project_owner__":true,"owner_user_id":"b"}'""",
            "description=NULL",
        ),
        ("archived_at=now()", "archived_at=NULL"),
    ]:
        with engine.begin() as conn:
            conn.exec_driver_sql(f"UPDATE projects SET {change} WHERE id=1")
        denied()
        remaining = client.get("/api/media/document-artifacts").json()["documents"]
        assert [doc["title"] for doc in remaining] == ["ordinary.txt"]
        with engine.begin() as conn:
            conn.execute(text(f"UPDATE projects SET {undo} WHERE id=1"))
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE uploaded_documents SET deleted_at=now() WHERE id=:id"),
            {"id": root["id"]},
        )
    denied()


@pytest.mark.usefixtures("temporary_postgres")
def test_structured_view(authority_env, monkeypatch, tmp_path):  # noqa: F811
    round_trip(authority_env, monkeypatch, tmp_path, check_workspace)


def round_trip(env, monkeypatch, tmp_path, check, replies=None):
    config, engine, db, request, app = env
    url = engine.url.render_as_string(hide_password=False)
    monkeypatch.setenv("STORAGE_BASE_PATH", str(tmp_path / "original"))
    monkeypatch.setenv("IMPORT_STAGING_BASE_PATH", str(tmp_path / "private"))
    storage = StorageManager("local", base_path=str(tmp_path / "original"))
    with engine.begin() as conn:
        conn.execute(text("UPDATE projects SET name='General' WHERE id=1"))
    source.script_http(monkeypatch, replies or fixture_source())
    binary.transport(monkeypatch)
    job = admit(db, request)
    attempt = ingestion.begin_notion_structured_import_attempt(db, job["job_id"])
    _run_dispatch(db, app, attempt, publish=True)
    credentials.disconnect(db, "a")

    def offline(*args, **kwargs):
        pytest.fail("No provider access permitted")

    monkeypatch.setattr(source.service.requests, "request", offline)
    monkeypatch.setattr(binary.files, "_open", offline)
    with engine.begin() as conn:
        conn.execute(
            text(
                """INSERT INTO uploaded_documents
            (id,user_id,project_id,filename,filesize,mime_type,src_url,parsed_text)
            VALUES (:id,'a',1,'ordinary.txt',5,'text/plain','/media/documents/ordinary.txt','Hello')"""
            ),
            {"id": str(uuid4())},
        )
    storage.upload_file(b"Hello", "documents/ordinary.txt", "text/plain")
    archive = Path(build_account_export_zip(PgDB(url), SimpleNamespace(id="a")))
    data = archive.read_bytes()
    archive.unlink()
    check(monkeypatch, db, storage, engine, "original")
    name = "g4_" + uuid4().hex
    dest = _database_url(url, name)
    target = create_engine(dest)
    with psycopg.connect(_admin_url(url), autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{name}"')
        try:
            cfg = Config(config.config_file_name)
            cfg.set_main_option("sqlalchemy.url", dest)
            cfg.set_main_option(
                "script_location", str(Path("guardian/db/migrations").resolve())
            )
            monkeypatch.setenv("DATABASE_URL", dest)
            monkeypatch.setenv("GUARDIAN_DATABASE_URL", dest)
            command.upgrade(cfg, "head")
            with target.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO users (id,username,password_hash,role) VALUES ('a','a','x','guest'),('b','b','x','guest')"
                    )
                )
            clean = StorageManager("local", base_path=str(tmp_path / "restored"))
            assert AccountRestoreService(PgDB(dest), storage=clean).restore_from_zip(
                data, user_id="a"
            )["ok"]
            monkeypatch.setenv("STORAGE_BASE_PATH", str(tmp_path / "restored"))
            check(
                monkeypatch,
                SimpleNamespace(get_session=sessionmaker(target)),
                clean,
                target,
                "restored",
            )
        finally:
            target.dispose()
            admin.execute(f'DROP DATABASE "{name}" WITH (FORCE)')
