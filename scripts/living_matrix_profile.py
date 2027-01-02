"""LM-002 offline smoke test. Only the bundled, digest-checked stub image can run."""
import argparse
from contextlib import ExitStack
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
import uuid

CACHE = Path(__file__).resolve().parents[1] / "fixtures" / "living-matrix"
CONTRACTS = {
    "os": ("agent-matrix/matrix-os", "/fixture/run", "run-envelope-v2"),
    "context": ("agent-matrix/matrix-context", "/v1/recall", "context-pack-v1"),
    "planner": ("agent-matrix/matrix-ai", "/v2/deliberate", "plan-ir-v2"),
    "policy": ("agent-matrix/matrix-guardian", "/v1/evaluate", "policy-grant"),
    "budget": ("agent-matrix/matrix-treasury", "/v1/budget/grant", "budget-grant"),
    "compiler": ("agent-matrix/matrix-architect", "/v2/compile", "work-graph-v1"),
    "runtime": ("agent-matrix/matrix-runtime", "/v1/workflows", "workflow-v1"),
    "driver": ("agent-matrix/matrix-hive-driver", "/v2/runs", "hive-job-v2"),
    "verifier": ("agent-matrix/matrixlab", "/fixture/evidence", "evidence-bundle-v2"),
}
FIELDS = {"name", "repository", "revision", "path", "schema_version", "image_digest", "health_probe", "mode"}
MAX_BYTES = 65536
HELLO_DIGEST = "sha256:98e6c222c911f959732b4fdd5e5c0638a77c1b9c74d77a78cdc7907f65778945"


def digest(raw):
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def validate(profile, fixture, image):
    require(isinstance(profile, dict) and set(profile) == {"version", "fixture_digest", "services"}
            and type(profile["version"]) is int and profile["version"] == 1
            and isinstance(profile["services"], list), "invalid profile")
    require(profile["fixture_digest"] == digest(fixture) == HELLO_DIGEST, "fixture digest mismatch")
    services = {}
    for row in profile["services"]:
        require(isinstance(row, dict) and set(row) == FIELDS and all(isinstance(v, str) for v in row.values()),
                "missing or unknown service field")
        name = row["name"]
        require(name in CONTRACTS and name not in services, "unknown or duplicate service")
        require(row["mode"] == "stub", "only stub mode is supported")
        require(row["health_probe"] == "/healthz", "invalid health probe")
        require((row["repository"], row["path"], row["schema_version"]) == CONTRACTS[name],
                "unexpected service contract")
        require(re.fullmatch("[0-9a-f]{40}", row["revision"]) and row["revision"] != "0" * 40,
                "expected full revision")
        require(row["image_digest"] == digest(image), "unavailable or unpinned stub image")
        services[name] = row
    require(services.keys() == CONTRACTS.keys(), "incomplete service set")
    return services


def stop(process):
    if process.poll() is None:
        process.kill()
    process.wait(timeout=3)


def reap(process):
    try:
        process.wait(timeout=0.5)
    except subprocess.TimeoutExpired:
        stop(process)


class Worker:
    """One run-owned process and one unnamed Unix socket pair. No TCP listener."""

    def __init__(self, stack, row, label, directory, deadline):
        self.row = row
        self.deadline = deadline
        self.sock, child = socket.socketpair()
        stack.enter_context(self.sock)
        with child:
            self.process = subprocess.Popen(
                ["unshare", "--user", "--map-root-user", "--net", "--", sys.executable,
                 "-I", "-S", "-B", "stub.py", row["name"], label, row["path"]],
                cwd=directory, env={"PATH": os.defpath, "LANG": "C.UTF-8"},
                stdin=child, stdout=child, close_fds=True,
            )
        stack.callback(reap, self.process)
        self.stream = stack.enter_context(self.sock.makefile("rb"))
        hello = self.exchange(row["health_probe"], {})
        require(hello.get("label") == label and hello.get("name") == row["name"]
                and hello.get("mode") == "stub" and hello.get("network")
                and hello["network"] != os.readlink("/proc/self/ns/net"), "isolation or probe failure")
        self.receipt = {**row, **hello, "pid": self.process.pid, "status": "ready"}

    def exchange(self, path, body):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("offline run deadline")
        self.sock.settimeout(min(remaining, 5))
        wire = json.dumps({"path": path, "body": body}, allow_nan=False).encode() + b"\n"
        require(len(wire) <= MAX_BYTES, "oversized request")
        self.sock.sendall(wire)
        reply = self.stream.readline(MAX_BYTES + 1)
        if not reply or not reply.endswith(b"\n") or len(reply) > MAX_BYTES:
            raise OSError("missing or oversized worker response")
        result = json.loads(reply, object_pairs_hook=unique)
        require(isinstance(result, dict), "expected an object")
        return result

    def call(self, body):
        result = self.exchange(self.row["path"], body)
        if self.process.wait(timeout=1) != 0:
            raise OSError("worker failed after responding")
        self.receipt.update(status="responded", response_digest=digest(json.dumps(result, sort_keys=True).encode()))
        return result


def exercise(workers, records, label, stop_verifier):
    run = workers["os"].call({})
    require(run == records["run-envelope-v2"], "envelope mismatch")
    trace = {"matrix_run_id": run["run_id"], "trace_id": run["trace_id"]}
    recall = workers["context"].call({"query": run["goal"], "scope": "/fixture", "max_tokens": 1600})
    plan = workers["planner"].call({"goal": run["goal"], "context": recall["pack"]["items"],
                                    "capabilities": ["mcp.hello.read"]})["selected"]
    require(plan == records["plan-ir-v2"], "plan mismatch")
    policy = workers["policy"].call({"plan": plan})
    require(policy == records["policy-grant"] and policy["plan_id"] == plan["plan_id"]
            and policy["decision"] == "require_sandbox" and policy["allowed_capabilities"] == ["mcp.hello.read"],
            "invalid policy")
    budget = workers["budget"].call({"plan": plan})
    require(budget == records["budget-grant"] and budget["plan_id"] == plan["plan_id"]
            and budget["hard_stop"] is True and budget["max_tokens"] == 0 and budget["max_mxu"] == 1
            and budget["limits"]["max_tool_calls"] == 1, "invalid budget")
    graph = workers["compiler"].call({"plan": plan})
    require(graph == records["work-graph-v1"] and graph["plan_id"] == plan["plan_id"], "wrong graph")
    workflow = workers["runtime"].call({"trace_id": run["trace_id"], "plan_id": plan["plan_id"],
                                        "graph_id": graph["graph_id"]})
    require(workflow.get("run_id") == "workflow-" + label, "wrong workflow")
    job = workers["driver"].call({"work_graph": graph, "policy_grant": policy, "budget_grant": budget,
                                  "trace": trace, "workspace": {"id": "fixture"}, "tenant": {"id": run["tenant_id"]}})
    require(job.get("run_id") == "job-" + label and job.get("tool_calls") == 1, "wrong driver outcome")
    verifier = workers["verifier"]
    if stop_verifier:
        stop(verifier.process)
    verdict = "uncertain"
    try:
        proof = verifier.call({"trace": trace, "job_id": job["run_id"], "artifact": job["artifact"]})
        expected = deepcopy(records["evidence-bundle-v2"])
        expected["provenance"]["hive_run_id"] = job["run_id"]
        expected["step_evidence"][0]["artifacts"][0]["digest"] = digest(json.dumps("Hello, stdio World!").encode())
        if (proof == expected and proof["run_id"] == run["run_id"] and proof["plan_id"] == plan["plan_id"]
                and proof["status"] == "passed" and proof["verdict"] == "pass"
                and job["artifact"] == {"ref": "fixture://hello/response", "text": "Hello, stdio World!"}):
            verdict = "pass"
        elif proof.get("status") == "failed" and proof.get("verdict") == "fail":
            verdict = "fail"
    except (OSError, ValueError, subprocess.TimeoutExpired):
        verifier.receipt["status"] = "unavailable"
    return {"run_id": run["run_id"], "trace_id": run["trace_id"], "plan_id": plan["plan_id"],
            "workflow_id": workflow["run_id"], "job_id": job["run_id"], "tool_calls": job["tool_calls"],
            "verdict": verdict, "publication_eligible": False}


def run_profile(*, stop_verifier=False):
    profile = json.loads((CACHE / "services.json").read_bytes(), object_pairs_hook=unique)
    fixture = (CACHE / "hello.json").read_bytes()
    image = (CACHE / "stub.py").read_bytes()
    services = validate(profile, fixture, image)
    records = json.loads(fixture, object_pairs_hook=unique)
    label = "lm002-" + uuid.uuid4().hex
    deadline = time.monotonic() + 30
    with tempfile.TemporaryDirectory(prefix=label + "-") as directory, ExitStack() as stack:
        # The checked bytes are the ones run. Never use a path or command from the manifest.
        (Path(directory) / "stub.py").write_bytes(image)
        (Path(directory) / "hello.json").write_bytes(fixture)
        workers = {name: Worker(stack, row, label, directory, deadline) for name, row in services.items()}
        result = exercise(workers, records, label, stop_verifier)
    for worker in workers.values():
        worker.receipt["returncode"] = worker.process.returncode
    return {**result, "label": label, "mode": "stub", "fixture_digest": digest(fixture),
            "profile_digest": digest(json.dumps(profile, sort_keys=True).encode()),
            "services": {name: worker.receipt for name, worker in workers.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stop-verifier", action="store_true", help="inject loss after driver completion")
    args = parser.parse_args()
    try:
        result = run_profile(stop_verifier=args.stop_verifier)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(f"Offline profile stopped. {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return int(result["verdict"] != ("uncertain" if args.stop_verifier else "pass"))


if __name__ == "__main__":
    sys.exit(main())
