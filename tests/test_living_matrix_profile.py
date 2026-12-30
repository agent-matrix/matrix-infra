"""Offline profile acceptance checks. No cloud account, registry or container engine."""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


sys.path.insert(0, str(ROOT / "scripts"))
import living_matrix_profile as profile


class EntryPoint(unittest.TestCase):
    def test_local_target(self):
        command = subprocess.run(["make", "-n", "living-matrix"], cwd=ROOT, text=True,
                                 capture_output=True, check=True).stdout.strip()
        self.assertEqual(command, "python3 -I -S -B scripts/living_matrix_profile.py")


class Pins(unittest.TestCase):
    def setUp(self):
        cache = profile.CACHE
        self.doc = json.loads((cache / "services.json").read_bytes())
        self.fixture = (cache / "hello.json").read_bytes()
        self.image = (cache / "stub.py").read_bytes()

    def test_scoped_profile(self):
        result = profile.validate(self.doc, self.fixture, self.image)
        self.assertEqual(set(result), {"os", "context", "planner", "policy", "budget",
                                       "compiler", "runtime", "driver", "verifier"})
        self.assertEqual(result["os"]["revision"], "02880eb2e4d20caffa37be8c1275608104854a6e")

    def test_invalid_profiles_block_startup(self):
        for mutation in (
            lambda rows: rows.append(rows[0]),
            lambda rows: rows.pop(),
            lambda rows: rows[0].update(image_digest="example:latest"),
            lambda rows: rows[0].update(image="example:latest"),
            lambda rows: rows[0].pop("health_probe"),
            lambda rows: rows[0].update(health_probe=""),
            lambda rows: rows[0].update(revision="ultimate"),
            lambda rows: rows[0].update(mode="live"),
            lambda rows: rows[0].update(mode="isolated"),
            lambda rows: rows[0].update(path="https://invalid.example"),
            lambda rows: rows[0].update(schema_version="future"),
        ):
            doc = deepcopy(self.doc)
            mutation(doc["services"])
            with self.subTest(rows=doc["services"][0]), self.assertRaises(ValueError):
                profile.validate(doc, self.fixture, self.image)

    def test_cache_integrity_before_any_process(self):
        for damage in ("hello.json", "stub.py", "services.json"):
            with self.subTest(file=damage), tempfile.TemporaryDirectory() as tmp:
                cache = Path(tmp)
                for name in ("hello.json", "stub.py", "services.json"):
                    data = (profile.CACHE / name).read_bytes()
                    (cache / name).write_bytes(data + (b"!" if name == damage else b""))
                with patch.object(profile, "CACHE", cache), patch.object(subprocess, "Popen") as start:
                    with self.assertRaises(ValueError):
                        profile.run_profile()
                    start.assert_not_called()
                    (cache / damage).unlink()
                    with self.assertRaises(FileNotFoundError):
                        profile.run_profile()
                    start.assert_not_called()

    def test_duplicate_json_field(self):
        with self.assertRaises(ValueError):
            json.loads('{"mode":"live","mode":"stub"}', object_pairs_hook=profile.unique)


class OfflineRun(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.parent = Path(root.name)
        self.foreign = self.parent / "lm002-other-test"
        self.foreign.mkdir()
        (self.foreign / "keep").write_text("another run")
        self.processes = []
        self.original = subprocess.Popen
        for tool in (patch.object(tempfile, "tempdir", str(self.parent)),
                     patch.object(subprocess, "Popen", self.spawn),
                     patch.dict(os.environ, {"HOME": str(self.foreign), "CLOUD_TOKEN": "sentinel"})):
            tool.start()
            self.addCleanup(tool.stop)

    def spawn(self, args, **kwargs):
        self.assertEqual(args[:5], ["unshare", "--user", "--map-root-user", "--net", "--"])
        self.assertEqual(set(kwargs["env"]), {"PATH", "LANG"})
        self.assertNotIn("sentinel", str(args))
        child = self.original(args, **kwargs)
        self.processes.append(child)
        return child

    def assert_clean(self):
        self.assertEqual(list(self.parent.iterdir()), [self.foreign])
        self.assertEqual((self.foreign / "keep").read_text(), "another run")
        for child in self.processes:
            self.assertIsNotNone(child.returncode)
            with self.assertRaises(ChildProcessError):
                os.waitpid(child.pid, os.WNOHANG)

    def test_clean_boot_then_verifier_loss(self):
        labels = set()
        for lost, verdict in ((False, "pass"), (True, "uncertain")):
            result = profile.run_profile(stop_verifier=lost)
            self.assert_clean()
            labels.add(result["label"])
            self.assertEqual((result["run_id"], result["trace_id"], result["plan_id"]), ("r1", "t1", "p1"))
            self.assertNotEqual(result["workflow_id"], result["job_id"])
            self.assertEqual(result["verdict"], verdict)
            self.assertFalse(result["publication_eligible"])
            self.assertEqual(result["tool_calls"], 1)
            self.assertNotIn("sentinel", json.dumps(result))
            rows = result["services"]
            self.assertEqual(len({s["network"] for s in rows.values()}), len(profile.CONTRACTS))
            for name, row in rows.items():
                self.assertEqual(row["label"], result["label"])
                self.assertEqual(row["mode"], "stub")
                if lost and name == "verifier":
                    self.assertLess(row["returncode"], 0)
                    self.assertEqual(row["status"], "unavailable")
                else:
                    self.assertEqual(row["returncode"], 0)
                    self.assertEqual(row["status"], "responded")
        self.assertEqual(len(labels), 2)
        self.assertEqual(len(self.processes), 2 * len(profile.CONTRACTS))

    def test_failed_probe_reaps_every_started_worker(self):
        original = profile.Worker.exchange

        def break_second(worker, path, body):
            if len(self.processes) == 2:
                return {"mode": "live"}
            return original(worker, path, body)

        with patch.object(profile.Worker, "exchange", break_second), self.assertRaises(ValueError):
            profile.run_profile()
        self.assertEqual(len(self.processes), 2)
        self.assert_clean()

    def test_no_fallback_without_namespace_support(self):
        with patch.object(subprocess, "Popen", side_effect=PermissionError) as attempt:
            with self.assertRaises(PermissionError):
                profile.run_profile()
            attempt.assert_called_once()
        self.assert_clean()

    def test_wrong_job_proof_cannot_pass(self):
        original = profile.Worker.call

        def mismatch(worker, body):
            response = original(worker, body)
            if worker.row["name"] == "verifier":
                response["provenance"]["hive_run_id"] = "previous-job"
            return response

        with patch.object(profile.Worker, "call", mismatch):
            outcome = profile.run_profile()
        self.assertEqual(outcome["verdict"], "uncertain")
        self.assertFalse(outcome["publication_eligible"])
        self.assert_clean()


if __name__ == "__main__":
    unittest.main()
