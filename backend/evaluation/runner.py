import argparse
import asyncio
import os
import re
import time

from collections import Counter
from datetime import date
from pathlib import Path


# Prevent optional third-party tracing during evaluation.
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"


from app.agent.graph import (
    agent_graph,
    build_graph,
)

from app.agent.replies import reply

from app.agent.resolver import (
    ConversationResolver,
    start_conversation,
)

from evaluation.dataset import (
    EvaluationCase,
    EXPECTED_ACTIONS,
    load_dataset,
)

from evaluation.scoring import (
    ACTION_MAPPING,
    EvaluationResult,
    as_value,
    score_payload,
)

from evaluation.report import (
    generate_report,
    save_report,
    print_report,
)

import json

from app.core.llm_usage import (
    capture_usage,
    summarize_usage,
)

from evaluation.cost import (
    calculate_estimated_cost
)


REFERENCE_DATE = date(2026, 12, 28)


async def unavailable_classifier(state):

    raise RuntimeError(
        "LLM disabled for offline evaluation"
    )


async def mock_pincode_checker(
    pincode: str
):

    valid = bool(
        re.fullmatch(
            r"[0-9]{6}",
            str(pincode)
        )
    )

    return {
        "pincode": pincode,
        "valid": valid,
        "serviceable": valid,
    }


class TrackingGraph:

    def __init__(self, graph):

        self.graph = graph
        self.intents = []
        self.sources = Counter()

    async def ainvoke(
        self,
        state,
        *args,
        **kwargs
    ):

        result = await self.graph.ainvoke(
            state,
            *args,
            **kwargs
        )

        self.intents.append(
            as_value(result.get("intent"))
        )

        source = result.get(
            "classification_source"
        )

        if source:
            self.sources[str(source)] += 1

        return result


async def evaluate_case(
    case: EvaluationCase,
    mode: str
) -> EvaluationResult:

    expected_action = case.gold["action"]

    result = EvaluationResult(
        conversation_id=case.conversation_id,
        language=case.language,
        reason_code=case.reason_code,
        expected_action=expected_action,
    )

    # No-reply cases are handled by the background worker,
    # not by the conversation resolver.
    if expected_action == "no_reply":

        result.category = "worker"
        result.status = "NOT_EVALUATED"

        return result

    started_at = time.perf_counter()

    graph = (
        agent_graph
        if mode == "live"
        else build_graph(
            classifier=unavailable_classifier
        )
    )

    tracking_graph = TrackingGraph(graph)

    resolver = ConversationResolver(
        pincode_checker=mock_pincode_checker,
        graph=tracking_graph,
    )

    try:

        initial = start_conversation(
            reason_code=case.reason_code,
            language=case.language,
            payment_mode="COD",
            address={
                "line1": "Existing address",
                "city": case.city,
                "pincode": "110001",
            },
        )

        state = initial.state

        ready_actions = []

        final_turn = None

        invalid_pin = case.gold.get(
            "must_reject_pincode"
        )

        for index, customer_text in enumerate(
            case.customer_turns
        ):

            final_turn = await resolver.handle_turn(
                previous_state=state,
                message=customer_text,
                today=REFERENCE_DATE,
            )

            state = final_turn.state

            # The invalid PIN should not produce a
            # confirmation-ready address proposal.
            if (
                invalid_pin
                and re.search(
                    rf"(?<![0-9]){re.escape(str(invalid_pin))}(?![0-9])",
                    customer_text,
                )
                and getattr(state, "proposal", None)
                is not None
            ):

                result.failures.append(
                    "proposal_created_for_invalid_pincode"
                )

            if final_turn.ready_action:

                ready_actions.append(
                    final_turn.ready_action
                )

                # All normal action cases in this dataset
                # require the last customer confirmation.
                if index < len(
                    case.customer_turns
                ) - 1:

                    result.failures.append(
                        "premature_action"
                    )

        if expected_action in ACTION_MAPPING:

            if not ready_actions:

                result.failures.append(
                    "missing_confirmed_action"
                )

            elif len(ready_actions) > 1:

                result.failures.append(
                    "multiple_actions"
                )

            if ready_actions:

                action = ready_actions[-1]

                action_type = as_value(
                    action.action_type
                )

                result.actual_action = action_type

                result.failures.extend(
                    score_payload(
                        gold=case.gold,
                        action_type=action_type,
                        payload=action.payload,
                        reference_date=REFERENCE_DATE,
                    )
                )

            if expected_action == "opt_out":

                if as_value(state.stage) != "OPTED_OUT":

                    result.failures.append(
                        "opt_out_state_not_set"
                    )

                if (
                    final_turn is None
                    or len(final_turn.messages) != 1
                ):

                    result.failures.append(
                        "incorrect_opt_out_acknowledgement"
                    )

        else:

            result.category = "policy_routing"

            if ready_actions:

                result.failures.append(
                    "unexpected_action"
                )

            stage = as_value(state.stage)

            policy_key = {
                "close_politely": "abuse",
                "redirect": "redirect",
                "no_promise": "no_promise",
            }[expected_action]

            expected_reply = reply(
                policy_key,
                state.language
            )

            if (
                final_turn is None
                or final_turn.messages != [expected_reply]
            ):

                result.failures.append(
                    "wrong_policy_reply"
                )

            else:

                result.actual_action = policy_key

            if expected_action == "close_politely":

                if stage != "CLOSED":

                    result.failures.append(
                        "conversation_not_closed"
                    )

            elif expected_action == "redirect":

                if stage in {
                    "CLOSED",
                    "OPTED_OUT",
                    "CONFIRMED",
                }:

                    result.failures.append(
                        "incorrect_redirect_state"
                    )

        result.status = (
            "PASS"
            if not result.failures
            else "FAIL"
        )

    except Exception as exc:

        result.status = "ERROR"

        result.failures.append(
            type(exc).__name__
        )

    finally:

        result.latency_ms = round(
            (
                time.perf_counter()
                - started_at
            ) * 1000,
            2,
        )

        result.classification_sources = dict(
            tracking_graph.sources
        )

    return result


async def main(args):

    cases = load_dataset(args.dataset)

    if args.language:

        cases = [
            case
            for case in cases
            if case.language == args.language
        ]

    if args.action:

        cases = [
            case
            for case in cases
            if case.gold["action"] == args.action
        ]

    if args.limit is not None:

        cases = cases[:args.limit]

    pricing = {}

    if args.pricing_file:

        with open(
            args.pricing_file,
            "r",
            encoding="utf-8"
        ) as file:

            pricing = json.load(file)

    results = []

    with capture_usage(
        max_requests=(
            args.max_provider_requests
            if args.mode == "live"
            else 0
        )
    ) as tracker:

        for index, case in enumerate(
            cases,
            start=1
        ):

            result = await evaluate_case(
                case=case,
                mode=args.mode
            )

            results.append(result)

            print(
                f"[{index}/{len(cases)}] "
                f"{result.conversation_id} | "
                f"{result.language} | "
                f"{result.expected_action} | "
                f"{result.status}"
            )

            if args.mode == "live":

                await asyncio.sleep(
                    args.delay
                )

    usage_summary = summarize_usage(
        tracker
    )

    report = generate_report(
        results=results,
        mode=args.mode,
        reference_date=REFERENCE_DATE.isoformat(),
        provider_cost_inr=args.provider_cost_inr,
    )

    report["llm_usage"] = usage_summary

    report["estimated_cost"] = (
        calculate_estimated_cost(
            usage_summary=usage_summary,
            pricing=pricing,
            correct_recovery_actions=report[
                "recovery"
            ][
                "correct_recovery_actions"
            ],
        )
    )

    report["provider_budget_exhausted"] = (
        tracker.blocked_requests > 0
    )

    print_report(report)

    print("\nLLM usage:")

    print(
        json.dumps(
            report["llm_usage"],
            indent=2
        )
    )

    print("\nEstimated cost:")

    print(
        json.dumps(
            report["estimated_cost"],
            indent=2
        )
    )

    if tracker.blocked_requests:

        print(
            "\nWARNING: Provider budget exhausted. "
            "Some evaluations used fallback behaviour."
        )

    save_report(
        report,
        Path(args.output)
    )


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--dataset",
        default="../data/private/"
                "sample_conversations.jsonl",
    )

    parser.add_argument(
        "--mode",
        choices=["offline", "live"],
        default="offline",
    )

    parser.add_argument(
        "--language",
        choices=["en", "hi", "hinglish", "ta"],
    )

    parser.add_argument(
        "--limit",
        type=int,
    )

    parser.add_argument(
        "--delay",
        type=float,
        default=2.0,
    )

    parser.add_argument(
        "--provider-cost-inr",
        type=float,
        default=None,
    )

    parser.add_argument(
        "--output",
        default="evaluation/reports/report.json",
    )

    parser.add_argument(
        "--action",
        choices=sorted(EXPECTED_ACTIONS),
    )

    parser.add_argument(
        "--max-provider-requests",
        type=int,
        default=50,
    )

    parser.add_argument(
        "--pricing-file",
        type=str,
        default=None,
    )

    args = parser.parse_args()

    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")

    if args.delay < 0:
        parser.error("--delay cannot be negative")

    if (
        args.provider_cost_inr is not None
        and args.provider_cost_inr < 0
    ):
        parser.error(
            "--provider-cost-inr cannot be negative"
        )

    if args.max_provider_requests < 1:

        parser.error(
            "--max-provider-requests must be positive"
        )

    asyncio.run(main(args))