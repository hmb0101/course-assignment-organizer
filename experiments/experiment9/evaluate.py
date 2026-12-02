"""Evaluate the assignment draft workflow with a fixed, offline transport."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import mean
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
CASES = Path(__file__).with_name("cases.json")
ERROR_MESSAGES = {
    "TIMEOUT": "等待模型超时，可重试或手工录入。",
    "CONNECTION_ERROR": "连接中断，可手工录入。",
}


def assess(case, draft, result, response, task_id, assignments_unchanged):
    failed = draft.judge(case, result)["mismatches"]
    expected = case["expected"]
    if result["error"] != expected.get("error"):
        failed.append("error")
    if result["calls"] != expected["calls"]:
        failed.append("calls")
    if expected.get("message_contains", "") not in result["message"]:
        failed.append("message")
    if not assignments_unchanged:
        failed.append("database")
    if response is not None:
        fields = {key: val for key, val in result["form_seed"].items() if key in draft.FIELD_NAMES}
        if response["task_id"] != task_id or response["fields"] != fields or response["status"] != result["status"]:
            failed.append("api_mapping")
    return failed


def run_case(case, draft, client, assignment):
    task_id = str(uuid4())
    transport = case["transport"]
    result = response = None
    attempted = 0

    def transport_call(messages, env):
        nonlocal attempted
        attempted += 1
        if transport["kind"] == "preflight":
            raise AssertionError("Local preflight unexpectedly contacted the model transport")
        if transport["kind"] == "fault":
            code = transport["error"]
            raise draft.DraftError(code, ERROR_MESSAGES[code])
        return {"raw": transport["raw"], "usage": {}}

    production = draft.make_draft

    def observe(text, kind, env):
        nonlocal result
        result = production(text, kind, env, call=transport_call)
        return result

    before = assignment.objects.count()
    started = perf_counter()
    error = None
    try:
        if case["input_kind"] == "text":
            with patch.object(draft, "make_draft", side_effect=observe):
                http = client.post("/assignments/new/draft/", data={"task_id": task_id, "source_text": case["notice"]})
            if http.status_code != 200:
                raise RuntimeError(f"HTTP {http.status_code}")
            response = http.json()
        else:
            observe(case["notice"], case["input_kind"], Path(".env"))
        if result["calls"] != attempted:
            raise RuntimeError("Model call count does not match the observed transport attempts")
        failed = assess(case, draft, result, response, task_id, assignment.objects.count() == before)
    except Exception as exc:
        failed = ["execution"]
        error = f"{type(exc).__name__}: {exc}"
    return {
        "id": case["id"], "category": case["category"], "task_id": task_id,
        "input": case["notice"], "input_kind": case["input_kind"],
        "transport": transport["kind"], "elapsed_ms": round((perf_counter() - started) * 1000, 2),
        "verdict": "fail" if failed else "pass", "mismatches": failed,
        "error": error or (result and result["error"]), "transport_calls": attempted,
        "manual_review": None, "response": response, "result": result,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--ids", nargs="+", help="Optional case IDs for repeated checks")
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error("--repeat must be positive")
    case_data = CASES.read_bytes()
    cases = json.loads(case_data)
    if args.ids:
        if set(args.ids) - {case["id"] for case in cases}:
            parser.error("Unknown case ID")
        cases = [case for case in cases if case["id"] in args.ids]
    if args.output.exists():
        parser.error("--output must name a new file")

    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
    os.environ["DJANGO_DB_PATH"] = ":memory:"
    sys.path.insert(0, str(ROOT))
    import django
    from django.core.management import call_command
    from django.test import Client

    django.setup()
    from assignments.models import Assignment
    from experiments.experiment7 import draft

    call_command("migrate", verbosity=0)
    client = Client(raise_request_exception=False)
    items = [(number, case) for number in range(1, args.repeat + 1) for case in cases]
    rows = []
    try:
        for number, case in items:
            rows.append({"iteration": number, **run_case(case, draft, client, Assignment)})
    except KeyboardInterrupt:
        rows.extend(
            {"id": case["id"], "category": case["category"], "iteration": number,
             "input": case["notice"], "verdict": "not_run", "error": "INTERRUPTED",
             "manual_review": None}
            for number, case in items[len(rows):]
        )
    outcomes = Counter(row["verdict"] for row in rows)
    times = [row["elapsed_ms"] for row in rows if "elapsed_ms" in row]
    report = {
        "config": {
            "source_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
            "suite_sha256": sha256(case_data).hexdigest(),
            "model": draft.settings.MODEL, "temperature": draft.settings.TEMPERATURE,
            "max_tokens": draft.settings.MAX_TOKENS, "timeout_s": draft.settings.TIMEOUT,
            "thinking": draft.settings.ENABLE_THINKING,
            "prompt_sha256": sha256(draft.settings.PROMPT.encode()).hexdigest(),
            "mode": "offline_fixed_transport", "cache": False,
        },
        "summary": {
            "total": len(items), "pass": outcomes["pass"], "fail": outcomes["fail"],
            "not_run": outcomes["not_run"], "pass_percent": round(outcomes["pass"] * 100 / len(items), 2),
            "mean_ms": round(mean(times), 2) if times else None,
            "transport_calls": sum(row.get("transport_calls", 0) for row in rows),
            "cloud_calls": 0, "input_tokens_billed": 0, "output_tokens_billed": 0, "cost_cny": 0,
        },
        "cases": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps(report["summary"], ensure_ascii=False))
    for row in rows:
        if row["verdict"] != "pass":
            print(row["id"], row["iteration"], row["verdict"], row.get("mismatches"), row.get("error"))


if __name__ == "__main__":
    main()
