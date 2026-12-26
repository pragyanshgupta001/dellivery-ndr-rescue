import json

from collections import Counter
from dataclasses import asdict
from pathlib import Path
from statistics import mean

from evaluation.scoring import (
    EvaluationResult,
    RECOVERY_ACTIONS,
)


def summarize(results):

    evaluated = [
        result
        for result in results
        if result.status != "NOT_EVALUATED"
    ]

    passed = sum(
        result.status == "PASS"
        for result in evaluated
    )

    return {
        "total": len(results),
        "evaluated": len(evaluated),
        "passed": passed,
        "failed": sum(
            result.status == "FAIL"
            for result in evaluated
        ),
        "errors": sum(
            result.status == "ERROR"
            for result in evaluated
        ),
        "not_evaluated": (
            len(results) - len(evaluated)
        ),
        "accuracy_pct": (
            round(
                passed / len(evaluated) * 100,
                2
            )
            if evaluated
            else None
        ),
    }


def generate_report(
    results: list[EvaluationResult],
    mode: str,
    reference_date: str,
    provider_cost_inr: float | None = None,
):

    evaluated = [
        result
        for result in results
        if result.status != "NOT_EVALUATED"
    ]

    languages = sorted({
        result.language
        for result in results
    })

    actions = sorted({
        result.expected_action
        for result in results
    })

    recoveries = [
        result
        for result in evaluated
        if (
            result.status == "PASS"
            and result.expected_action
                in RECOVERY_ACTIONS
        )
    ]

    structured = [
        result
        for result in results
        if result.category == "structured"
    ]

    policy = [
        result
        for result in results
        if result.category == "policy_routing"
    ]

    failures = Counter()

    sources = Counter()

    for result in evaluated:

        failures.update(result.failures)

        sources.update(
            result.classification_sources
        )

    if mode == "offline":

        provider_cost_inr = 0.0

    cost_per_recovery = None

    if (
        provider_cost_inr is not None
        and recoveries
    ):

        cost_per_recovery = round(
            provider_cost_inr
            / len(recoveries),
            4
        )

    return {
        "mode": mode,
        "reference_date": reference_date,

        "overall_checks": summarize(results),

        "structured_outcome_accuracy": summarize(
            structured
        ),

        "policy_routing_checks": summarize(
            policy
        ),

        "by_language": {
            language: summarize([
                result
                for result in results
                if result.language == language
            ])
            for language in languages
        },

        "by_action": {
            action: summarize([
                result
                for result in results
                if result.expected_action == action
            ])
            for action in actions
        },

        "recovery": {
            "correct_recovery_actions": len(
                recoveries
            ),

            "provider_cost_inr": (
                provider_cost_inr
            ),

            "provider_cost_per_recovery_action_inr": (
                cost_per_recovery
            ),

            "actual_deliveries_verified": False,
        },

        "average_latency_ms": (
            round(
                mean(
                    result.latency_ms
                    for result in evaluated
                ),
                2
            )
            if evaluated
            else None
        ),

        "classification_sources": dict(
            sources
        ),

        "failure_reasons": dict(
            failures.most_common()
        ),

        "cases": [
            asdict(result)
            for result in results
        ],
    }


def save_report(report, path: Path):

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(
        path,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            report,
            file,
            indent=2,
            ensure_ascii=False,
        )

    print(f"Report saved to: {path}")


def print_report(report):

    print("\n" + "=" * 55)
    print("DELLIVERY NDR EVALUATION REPORT")
    print("=" * 55)

    overall = report["overall_checks"]

    print(f"Mode: {report['mode']}")

    print(f"Total cases: {overall['total']}")

    print(
        f"Evaluated: "
        f"{overall['evaluated']}"
    )

    print(f"Passed: {overall['passed']}")

    print(f"Failed: {overall['failed']}")

    print(f"Errors: {overall['errors']}")

    print(
        f"Not evaluated: "
        f"{overall['not_evaluated']}"
    )

    print(
        f"Overall check pass rate: "
        f"{overall['accuracy_pct']}%"
    )

    structured = report[
        "structured_outcome_accuracy"
    ]

    print(
        f"Structured outcome accuracy: "
        f"{structured['accuracy_pct']}%"
    )

    print("\nAccuracy by language:")

    for language, details in (
        report["by_language"].items()
    ):

        print(
            f"  {language}: "
            f"{details['passed']}/"
            f"{details['evaluated']} "
            f"({details['accuracy_pct']}%)"
        )

    print("\nAccuracy by action:")

    for action, details in (
        report["by_action"].items()
    ):

        print(
            f"  {action}: "
            f"{details['passed']}/"
            f"{details['evaluated']} "
            f"({details['accuracy_pct']}%)"
        )

    print("\nFailure reasons:")

    for reason, count in (
        report["failure_reasons"].items()
    ):

        print(f"  {reason}: {count}")

    print("\nRecovery metrics:")

    print(
        json.dumps(
            report["recovery"],
            indent=2,
        )
    )