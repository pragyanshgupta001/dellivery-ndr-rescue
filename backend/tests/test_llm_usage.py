import pytest

from app.core.llm_usage import (
    capture_usage,
    track_provider_request,
    summarize_usage,
    UsageBudgetExceeded,
)

from evaluation.cost import (
    calculate_estimated_cost
)


def test_provider_token_usage():

    with capture_usage() as tracker:

        with track_provider_request(
            "gnani",
            "test-model"
        ) as request:

            request.record_tokens({
                "prompt_tokens": 100,
                "completion_tokens": 20
            })

    summary = summarize_usage(tracker)

    assert summary["total_provider_requests"] == 1

    assert summary["total_input_tokens"] == 100

    assert summary["total_output_tokens"] == 20


def test_failed_provider_request():

    with capture_usage() as tracker:

        with pytest.raises(RuntimeError):

            with track_provider_request(
                "gnani",
                "test-model"
            ):

                raise RuntimeError(
                    "Provider unavailable"
                )

    summary = summarize_usage(tracker)

    provider = summary[
        "by_provider_model"
    ]["gnani/test-model"]

    assert provider["failed_requests"] == 1


def test_request_budget():

    with capture_usage(
        max_requests=1
    ) as tracker:

        with track_provider_request(
            "gnani",
            "test-model"
        ):

            pass

        with pytest.raises(
            UsageBudgetExceeded
        ):

            with track_provider_request(
                "groq",
                "test-model"
            ):

                pass

    assert len(tracker.requests) == 1

    assert tracker.blocked_requests == 1


def test_missing_token_usage():

    with capture_usage() as tracker:

        with track_provider_request(
            "gnani",
            "test-model"
        ):

            pass

    summary = summarize_usage(tracker)

    assert summary["missing_usage_requests"] == 1


def test_separate_evaluation_contexts():

    with capture_usage() as first:

        with track_provider_request(
            "gnani",
            "test-model"
        ):

            pass

    with capture_usage() as second:

        assert len(second.requests) == 0

    assert len(first.requests) == 1


def test_cost_calculation():

    with capture_usage() as tracker:

        with track_provider_request(
            "gnani",
            "test-model"
        ) as request:

            request.record_tokens({
                "input_tokens": 1000,
                "output_tokens": 500
            })

    result = calculate_estimated_cost(
        usage_summary=summarize_usage(tracker),

        pricing={
            "gnani/test-model": {
                "input_per_million_inr": 100,
                "output_per_million_inr": 200
            }
        },

        correct_recovery_actions=2,
    )

    assert result[
        "estimated_llm_cost_inr"
    ] == pytest.approx(0.2)

    assert result[
        "estimated_cost_per_recovery_inr"
    ] == pytest.approx(0.1)


def test_missing_pricing_is_not_zero_cost():

    with capture_usage() as tracker:

        with track_provider_request(
            "groq",
            "test-model"
        ) as request:

            request.record_tokens({
                "input_tokens": 100,
                "output_tokens": 50
            })

    result = calculate_estimated_cost(
        usage_summary=summarize_usage(tracker),
        pricing={},
        correct_recovery_actions=1
    )

    assert result[
        "estimated_llm_cost_inr"
    ] is None

    assert (
        result["cost_estimate_complete"]
        is False
    )