"""Meaningful lifecycle failure checks; Docker/other host processes are never mutated."""

import importlib.util
import json
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "production_session", Path(__file__).with_name("production-session.py")
)
assert spec is not None and spec.loader is not None
life = importlib.util.module_from_spec(spec)
spec.loader.exec_module(life)


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.session = Path(self.temp.name)
        for name in ["runtime", "artifacts", "packet"]:
            (self.session / name).mkdir()
        self.m = {
            "schemaVersion": 1,
            "owner": "showcase-" + "a" * 16,
            "rootHash": life.hashlib.sha256(str(self.session).encode()).hexdigest(),
            "sessionPath": str(self.session),
            "source": str(self.session / "source"),
            "sourceRevision": "b" * 40,
            "repository": str(self.session),
            "phase": "failed",
            "ports": {"frontend": life.choose_port(), "backend": life.choose_port()},
            "frontendPlanned": False,
            "resources": [],
        }

    def owned(self, kind="container", identifier="c" * 64):
        labels = {life.LABEL: self.m["owner"], life.ROOT_LABEL: self.m["rootHash"]}
        return {
            "Id": identifier,
            "Name": self.m["owner"] + "-pg",
            "Config": {"Labels": labels},
            "Labels": labels,
            "State": {"Running": False},
        }

    def test_only_full_revision_is_accepted(self):
        for revision in ["main", "HEAD", "62bc6a9c48", "-x"]:
            with self.assertRaises(life.SessionError):
                life.create(revision, self.session)

    def test_path_symlink_and_escape_are_rejected(self):
        (self.session / "link").symlink_to(self.session / "runtime")
        for path in [self.session / "link", self.session / "../outside"]:
            with self.assertRaises(life.SessionError):
                life.safe_under(path, self.session)

    def test_port_collision_does_not_stop_listener(self):
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen()
            port = server.getsockname()[1]
            with self.assertRaises(life.SessionError):
                life.ports_free([port])
            self.assertEqual(server.getsockname()[1], port)

    def test_owner_root_and_identifier_are_all_required(self):
        for key in [life.LABEL, life.ROOT_LABEL]:
            obj = self.owned()
            obj["Config"]["Labels"][key] = "someone-else"
            with self.assertRaises(life.SessionError):
                life.require_owned(self.m, "container", obj, "c" * 64)
        with self.assertRaises(life.SessionError):
            life.require_owned(self.m, "container", self.owned(), "d" * 64)
        with self.assertRaises(life.SessionError):
            life.require_owned(self.m, "volume", self.owned("volume"), "other-volume")

    def test_planned_resource_survives_creation_interruption(self):
        with patch.object(life, "run", side_effect=life.SessionError("interruption")):
            with self.assertRaises(life.SessionError):
                life.allocate(
                    self.session, self.m, "network", "internal", ["--internal"]
                )
        saved = json.loads((self.session / "session.json").read_text())
        self.assertEqual(
            saved["resources"][0],
            {
                "kind": "network",
                "role": "internal",
                "name": self.m["owner"] + "-internal",
                "id": None,
            },
        )

    def test_interrupted_id_persistence_recovers_by_exact_planned_name(self):
        self.m["resources"] = [
            {
                "kind": "container",
                "role": "backend",
                "name": self.m["owner"] + "-backend",
                "id": None,
            }
        ]
        calls = []

        def run(args, **kwargs):
            calls.append(args)
            return "c" * 64 if args[1:3] == ["ps", "-aq"] else ""

        with (
            patch.object(life, "docker_inspect", return_value=self.owned()),
            patch.object(life, "run", side_effect=run),
        ):
            life.retire(self.session, self.m)
        self.assertIn(["docker", "rm", "c" * 64], calls)
        self.assertEqual(self.m["phase"], "retired")
        self.assertFalse(any("prune" in c or "--force" in c for c in calls))

    def test_wrong_owner_blocks_every_mutation(self):
        self.m["resources"] = [
            {"kind": "container", "role": "backend", "name": "other", "id": "c" * 64}
        ]
        obj = self.owned()
        obj["Config"]["Labels"][life.LABEL] = "other"
        with (
            patch.object(life, "docker_inspect", return_value=obj),
            patch.object(life, "run") as run,
        ):
            with self.assertRaises(life.SessionError):
                life.retire(self.session, self.m)
            run.assert_not_called()

    def test_unknown_owned_resource_blocks_retirement(self):
        with (
            patch.object(life, "run", return_value="unjournaled"),
            patch.object(life.os, "killpg") as kill,
        ):
            with self.assertRaises(life.SessionError):
                life.retire(self.session, self.m)
            kill.assert_not_called()

    def test_pid_reuse_start_mismatch_is_never_signalled(self):
        self.m["frontendPlanned"] = True
        life.atomic(
            self.session / "runtime/frontend.json",
            {
                "owner": self.m["owner"],
                "source": self.m["source"],
                "pid": 123,
                "started": "original-start",
                "command": str(
                    Path(self.m["source"])
                    / "frontend/src/node_modules/vite/bin/vite.js"
                ),
            },
        )
        ps = subprocess.CompletedProcess([], 0, "", "")
        with (
            patch.object(life.subprocess, "run", return_value=ps),
            patch.object(life, "run", return_value="reused-start"),
            patch.object(life.os, "killpg") as kill,
        ):
            with self.assertRaises(life.SessionError):
                life.frontend_identity(self.session, self.m)
            kill.assert_not_called()

    def test_edited_source_is_retained_before_docker_mutation(self):
        Path(self.m["source"]).mkdir()
        with (
            patch.object(life, "source_ok", side_effect=life.SessionError("edited")),
            patch.object(life, "docker_inspect") as inspect,
        ):
            with self.assertRaises(life.SessionError):
                life.retire(self.session, self.m, remove_source=True)
            inspect.assert_not_called()
        self.assertTrue(Path(self.m["source"]).exists())

    def test_retention_is_selective_and_never_copies_credentials(self):
        life.atomic(
            self.session / "runtime/backend-env.json",
            {
                "GUARDIAN_API_KEY": "session-key",
                "GUARDIAN_JWT_SECRET": "session-jwt",
                "DATABASE_URL": "postgresql://showcase:session-db@db:5432/showcase",
            },
        )
        (self.session / "artifacts/a.png").write_bytes(b"actual-checkpoint")
        (self.session / "artifacts/a.webm").write_bytes(b"actual-footage")
        (self.session / "artifacts/runtime.log").write_text(
            "session-key session-db session-jwt"
        )
        life.retain(self.session, self.m, "checkpoints")
        receipt = json.loads((self.session / "packet/artifacts.json").read_text())
        self.assertFalse((self.session / "artifacts/a.webm").exists())
        self.assertIn("artifacts/a.png", receipt["files"])
        self.assertEqual(receipt["discarded"][0]["path"], "artifacts/a.webm")
        self.assertEqual(
            receipt["discarded"][0]["sha256"],
            life.hashlib.sha256(b"actual-footage").hexdigest(),
        )
        self.assertNotIn(
            "session-key", (self.session / "artifacts/runtime.log").read_text()
        )
        self.assertNotIn("runtime/backend-env.json", receipt["files"])
        self.assertTrue((self.session / "runtime/backend-env.json").exists())

    def test_artifact_symlink_cannot_escape(self):
        (self.session / "artifacts/escape.png").symlink_to(
            self.session / "runtime/secret"
        )
        with self.assertRaises(life.SessionError):
            life.retain(self.session, self.m)

    def test_session_path_tampering_is_rejected(self):
        self.m["sessionPath"] = "/another/session"
        life.save(self.session, self.m)
        with self.assertRaises(life.SessionError):
            life.load(self.session)

    def test_daemon_failure_is_not_resource_absence(self):
        for message, absent in [
            ("Cannot connect to Docker daemon", False),
            ("Error: No such object: gone", True),
        ]:
            result = subprocess.CompletedProcess([], 1, "", message)
            with patch.object(life.subprocess, "run", return_value=result):
                if absent:
                    self.assertIsNone(life.docker_inspect("container", "gone"))
                else:
                    with self.assertRaises(life.SessionError):
                        life.docker_inspect("container", "gone")

    def test_only_known_mode_delta_is_normalized(self):
        name = "codex_runner/vendor/pi-coding-agent/node_modules/@aws-sdk/types/package.json"
        file = self.session / name
        file.parent.mkdir(parents=True)
        file.write_text("original bytes")
        for counts, expected in [("0 0 " + name, 0o755), ("1 1 " + name, 0o644)]:
            file.chmod(0o644)
            with patch.object(
                life, "run", side_effect=[name, "mode change 100755 => 100644", counts]
            ):
                life.normalize_install_mode(self.session)
            self.assertEqual(file.stat().st_mode & 0o777, expected)

    def test_memory_units_and_capacity_refusal(self):
        self.assertEqual(life.memory_bytes("1.5GiB"), 1610612736)
        self.assertEqual(life.memory_bytes("100MB"), 100000000)
        with self.assertRaises(life.SessionError):
            life.memory_bytes("unavailable")
        with patch.object(life, "run", side_effect=[str(1024**3), "900MiB / 1GiB"]):
            with self.assertRaises(life.SessionError):
                life.capacity(self.session)

    def test_capture_lock_excludes_concurrent_retirement(self):
        file = self.session / ".lock"
        with life.locked(file):
            with self.assertRaises(BlockingIOError):
                with life.locked(file):
                    self.fail("Concurrent lifecycle mutation acquired the capture lock")

    def test_command_record_cannot_authorize_another_executable(self):
        life.atomic(
            self.session / "runtime/frontend.json",
            {
                "owner": self.m["owner"],
                "source": self.m["source"],
                "pid": 123,
                "command": "",
                "started": "now",
            },
        )
        with patch.object(life.subprocess, "run") as process:
            with self.assertRaises(life.SessionError):
                life.frontend_identity(self.session, self.m)
            process.assert_not_called()

    def test_incomplete_capture_launch_is_retained(self):
        life.atomic(
            self.session / "runtime/capture-process.json", {"status": "launching"}
        )
        with (
            patch.object(life, "run", return_value=""),
            patch.object(life.os, "killpg") as kill,
        ):
            with self.assertRaises(life.SessionError):
                life.retire(self.session, self.m)
            kill.assert_not_called()

    def test_browser_profile_symlink_is_not_followed_or_removed(self):
        (self.session / "runtime/browser").symlink_to(
            self.session / "artifacts", target_is_directory=True
        )
        with (
            patch.object(life, "run", return_value=""),
            patch.object(life.shutil, "rmtree") as remove,
        ):
            with self.assertRaises(life.SessionError):
                life.retire(self.session, self.m)
            remove.assert_not_called()


if __name__ == "__main__":
    unittest.main()
