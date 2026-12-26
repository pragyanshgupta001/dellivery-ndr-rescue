"""Merge observed pytest worker results into a full resolver benchmark."""
import argparse
import copy
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

TEST_NAME = re.compile(r"test_dataset_no_reply\[([^\]]+)\]$")
STATUSES = {"PASS", "FAIL", "ERROR", "NOT_EVALUATED"}


def summarize(rows):
    evaluated = [row for row in rows if row["status"] != "NOT_EVALUATED"]
    passed = sum(row["status"] == "PASS" for row in evaluated)
    return {
        "total": len(rows),
        "evaluated": len(evaluated),
        "passed": passed,
        "failed": sum(row["status"] == "FAIL" for row in evaluated),
        "errors": sum(row["status"] == "ERROR" for row in evaluated),
        "not_evaluated": len(rows) - len(evaluated),
        "accuracy_pct": round(passed / len(evaluated) * 100, 2) if evaluated else None,
    }


def read_worker_results(xml_path):
    results = {}
    for test in ET.parse(xml_path).iter("testcase"):
        match = TEST_NAME.fullmatch(test.get("name", ""))
        if not match:
            continue

        case_id = match.group(1)
        if case_id in results:
            raise ValueError("Duplicate worker test result")

        if test.find("error") is not None:
            status = "ERROR"
        elif test.find("failure") is not None:
            status = "FAIL"
        elif test.find("skipped") is not None:
            status = "NOT_EVALUATED"
        else:
            status = "PASS"

        results[case_id] = status
    return results


def merge_report(base, worker_results):
    report = copy.deepcopy(base)
    rows = report["cases"]

    ids = [row["conversation_id"] for row in rows]
    if len(rows) != 300 or len(set(ids)) != 300:
        raise ValueError("Use a complete 300-case resolver report, not a filtered run")
    if any(row["status"] not in STATUSES for row in rows):
        raise ValueError("Invalid resolver case status")

    no_reply = [row for row in rows if row["expected_action"] == "no_reply"]
    expected_ids = {row["conversation_id"] for row in no_reply}
    if len(no_reply) != 21 or set(worker_results) != expected_ids:
        raise ValueError("Worker XML must contain exactly the 21 matching dataset cases")

    for row in no_reply:
        if row["status"] != "NOT_EVALUATED":
            raise ValueError("Use the original unmerged resolver report")
        status = worker_results[row["conversation_id"]]
        if status not in STATUSES:
            raise ValueError("Invalid worker case status")

        row["category"] = "worker"
        row["status"] = status
        row["actual_action"] = "NO_REPLY_HANDOFF" if status == "PASS" else None
        row["failures"] = {
            "PASS": [],
            "FAIL": ["worker_assertion_failed"],
            "ERROR": ["worker_execution_error"],
            "NOT_EVALUATED": ["worker_test_skipped"],
        }[status]

    report["resolver_only_checks"] = copy.deepcopy(base["overall_checks"])
    report["overall_checks"] = summarize(rows)
    report["worker_checks"] = summarize(no_reply)
    report["by_action"] = {
        action: summarize([row for row in rows if row["expected_action"] == action])
        for action in sorted({row["expected_action"] for row in rows})
    }
    report["by_language"] = {
        language: summarize([row for row in rows if row["language"] == language])
        for language in sorted({row["language"] for row in rows})
    }
    report["failure_reasons"] = dict(
        Counter(
            reason for row in rows
            if row["status"] != "NOT_EVALUATED"
            for reason in row.get("failures", [])
        ).most_common()
    )
    # Keep original latency, LLM usage, structured/policy metrics and costs:
    # clock-advanced worker tests are not timed customer interactions.
    report["latency_scope"] = "resolver_only"
    report["worker_evaluation"] = {
        "method": "postgresql_integration_tests_with_simulated_scheduler_clock",
        "live_tms_requests": False,
        "reminder_minutes": 60,
        "handoff_after_reminder_minutes": 60,
    }
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True, type=Path)
    parser.add_argument("--worker-junit", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    if args.output.resolve() in {args.base.resolve(), args.worker_junit.resolve()}:
        parser.error("Choose a new output file")
    with args.base.open(encoding="utf-8") as file:
        base = json.load(file)

    report = merge_report(base, read_worker_results(args.worker_junit))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as file:
        json.dump(report, file, indent=2, ensure_ascii=False)

    print("Worker checks:", json.dumps(report["worker_checks"], indent=2))
    print("Combined checks:", json.dumps(report["overall_checks"], indent=2))
    print(f"Report saved to: {args.output}")


if __name__ == "__main__":
    main()
