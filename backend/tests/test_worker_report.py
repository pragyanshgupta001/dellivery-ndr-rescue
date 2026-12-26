import tempfile
import unittest
from pathlib import Path

from evaluation.merge_worker_report import merge_report, read_worker_results, summarize


def baseline():
    rows = [
        {
            "conversation_id": f"TEST{i:03d}",
            "language": "en",
            "expected_action": "no_reply" if i < 21 else "reattempt",
            "status": "NOT_EVALUATED" if i < 21 else "PASS",
            "category": "worker" if i < 21 else "structured",
            "failures": [],
        }
        for i in range(300)
    ]
    return {
        "cases": rows, "overall_checks": summarize(rows),
        "llm_usage": {"total_provider_requests": 5},
        "estimated_cost": {"estimated_llm_cost_inr": 1.5},
        "average_latency_ms": 3.0,
    }


def worker_results():
    return {f"TEST{i:03d}": "PASS" for i in range(21)}


class WorkerReportTests(unittest.TestCase):
    def test_full_merge(self):
        base = baseline()
        report = merge_report(base, worker_results())
        self.assertEqual(report["overall_checks"]["passed"], 300)
        self.assertEqual(report["overall_checks"]["not_evaluated"], 0)
        self.assertEqual(report["worker_checks"]["passed"], 21)
        self.assertEqual(report["resolver_only_checks"]["evaluated"], 279)
        self.assertEqual(report["llm_usage"], base["llm_usage"])
        self.assertEqual(report["estimated_cost"], base["estimated_cost"])
        self.assertEqual(report["average_latency_ms"], 3.0)
        self.assertEqual(base["cases"][0]["status"], "NOT_EVALUATED")

    def test_mixed_results(self):
        observed = worker_results()
        observed["TEST000"] = "FAIL"
        observed["TEST001"] = "ERROR"
        observed["TEST002"] = "NOT_EVALUATED"
        report = merge_report(baseline(), observed)
        self.assertEqual(report["worker_checks"]["passed"], 18)
        self.assertEqual(report["worker_checks"]["failed"], 1)
        self.assertEqual(report["worker_checks"]["errors"], 1)
        self.assertEqual(report["overall_checks"]["not_evaluated"], 1)
        self.assertEqual(report["overall_checks"]["evaluated"], 299)

    def test_reject_missing_case(self):
        observed = worker_results()
        del observed["TEST000"]
        with self.assertRaises(ValueError):
            merge_report(baseline(), observed)

    def test_parse_actual_junit_statuses(self):
        xml = """<testsuites><testsuite>
          <testcase name="test_dataset_no_reply[TEST000]"/>
          <testcase name="test_dataset_no_reply[TEST001]"><failure/></testcase>
          <testcase name="test_dataset_no_reply[TEST002]"><error/></testcase>
          <testcase name="test_dataset_no_reply[TEST003]"><skipped/></testcase>
          <testcase name="other_test"/>
        </testsuite></testsuites>"""
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "worker.xml"
            path.write_text(xml, encoding="utf-8")
            self.assertEqual(
                read_worker_results(path),
                {"TEST000": "PASS", "TEST001": "FAIL", "TEST002": "ERROR", "TEST003": "NOT_EVALUATED"},
            )
