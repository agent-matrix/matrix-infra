"""One health probe and one request per worker. No subprocesses or external services."""
import hashlib
import json
import os
from pathlib import Path
import sys


def expect(value, expected):
    if value != expected:
        raise ValueError("unexpected fixture request")


def handle(role, data, records, label):
    run = records["run-envelope-v2"]
    plan = records["plan-ir-v2"]
    graph = records["work-graph-v1"]
    trace = {"matrix_run_id": run["run_id"], "trace_id": run["trace_id"]}
    if role == "os":
        expect(data, {})
        return run
    if role == "context":
        expect(data, {"query": run["goal"], "scope": "/fixture", "max_tokens": 1600})
        return {"pack": {"items": []}}
    if role == "planner":
        expect(data, {"goal": run["goal"], "context": [], "capabilities": ["mcp.hello.read"]})
        return {"selected": plan}
    if role in {"policy", "budget", "compiler"}:
        expect(data, {"plan": plan})
        return records[{"policy": "policy-grant", "budget": "budget-grant",
                        "compiler": "work-graph-v1"}[role]]
    if role == "runtime":
        expect(data, {"trace_id": run["trace_id"], "plan_id": plan["plan_id"], "graph_id": graph["graph_id"]})
        return {"run_id": "workflow-" + label}
    if role == "driver":
        expect(data, {"work_graph": graph, "policy_grant": records["policy-grant"],
                      "budget_grant": records["budget-grant"], "trace": trace,
                      "workspace": {"id": "fixture"}, "tenant": {"id": run["tenant_id"]}})
        return {"run_id": "job-" + label, "tool_calls": 1,
                "artifact": {"ref": "fixture://hello/response", "text": "Hello, stdio World!"}}
    if role == "verifier":
        expect(data["job_id"], "job-" + label)
        expect(data["trace"], trace)
        artifact = data["artifact"]
        expect(artifact["ref"], "fixture://hello/response")
        proof = records["evidence-bundle-v2"]
        if artifact["text"] != "Hello, stdio World!":
            return {"status": "failed", "verdict": "fail"}
        # Bind the fixture's placeholder digest to the actual simulated response.
        content = json.dumps(artifact["text"]).encode()
        proof["step_evidence"][0]["artifacts"][0]["digest"] = "sha256:" + hashlib.sha256(content).hexdigest()
        proof["provenance"]["hive_run_id"] = data["job_id"]
        return proof
    raise ValueError("unknown fixture role")


def main():
    role, label, route = sys.argv[1:]
    records = json.loads(Path("hello.json").read_bytes())
    probe = sys.stdin.buffer.readline(65537)
    if not probe:
        return
    expect(json.loads(probe), {"path": "/healthz", "body": {}})
    print(json.dumps({"name": role, "mode": "stub", "label": label,
                      "network": os.readlink("/proc/self/ns/net")}), flush=True)
    message = sys.stdin.buffer.readline(65537)
    if message:
        request = json.loads(message)
        expect(request["path"], route)
        print(json.dumps(handle(role, request["body"], records, label)), flush=True)


if __name__ == "__main__":
    main()
