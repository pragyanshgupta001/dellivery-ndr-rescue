from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from collections import defaultdict


class UsageBudgetExceeded(RuntimeError):
    pass


@dataclass
class ProviderRequest:

    provider: str
    model: str

    input_tokens: int | None = None
    output_tokens: int | None = None

    status: str = "PENDING"

    def record_tokens(
        self,
        usage: dict | None
    ):

        if not isinstance(usage, dict):
            return

        input_tokens = usage.get(
            "input_tokens",
            usage.get("prompt_tokens")
        )

        output_tokens = usage.get(
            "output_tokens",
            usage.get("completion_tokens")
        )

        if (
            type(input_tokens) is int
            and input_tokens >= 0
        ):
            self.input_tokens = input_tokens

        if (
            type(output_tokens) is int
            and output_tokens >= 0
        ):
            self.output_tokens = output_tokens


@dataclass
class UsageTracker:

    max_requests: int | None = None

    requests: list[ProviderRequest] = field(
        default_factory=list
    )

    blocked_requests: int = 0


current_tracker: ContextVar[
    UsageTracker | None
] = ContextVar(
    "current_llm_usage_tracker",
    default=None
)


@contextmanager
def capture_usage(
    max_requests: int | None = None
):

    tracker = UsageTracker(
        max_requests=max_requests
    )

    token = current_tracker.set(tracker)

    try:
        yield tracker

    finally:
        current_tracker.reset(token)


@contextmanager
def track_provider_request(
    provider: str,
    model: str
):

    tracker = current_tracker.get()

    if tracker is not None:

        if (
            tracker.max_requests is not None
            and len(tracker.requests)
                >= tracker.max_requests
        ):

            tracker.blocked_requests += 1

            raise UsageBudgetExceeded(
                "Evaluation provider request limit reached"
            )

    request = ProviderRequest(
        provider=provider,
        model=model
    )

    if tracker is not None:
        tracker.requests.append(request)

    try:

        yield request

        request.status = "SUCCEEDED"

    except BaseException:

        request.status = "FAILED"

        raise


def summarize_usage(
    tracker: UsageTracker
) -> dict:

    grouped = defaultdict(
        lambda: {
            "requests": 0,
            "successful_requests": 0,
            "failed_requests": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "requests_with_missing_usage": 0,
        }
    )

    for request in tracker.requests:

        key = (
            f"{request.provider}/"
            f"{request.model}"
        )

        group = grouped[key]

        group["requests"] += 1

        if request.status == "SUCCEEDED":
            group["successful_requests"] += 1

        else:
            group["failed_requests"] += 1

        if (
            request.input_tokens is None
            or request.output_tokens is None
        ):

            group[
                "requests_with_missing_usage"
            ] += 1

        group["input_tokens"] += (
            request.input_tokens or 0
        )

        group["output_tokens"] += (
            request.output_tokens or 0
        )

    providers = dict(grouped)

    return {
        "total_provider_requests": len(
            tracker.requests
        ),

        "blocked_requests": (
            tracker.blocked_requests
        ),

        "request_budget": (
            tracker.max_requests
        ),

        "total_input_tokens": sum(
            value["input_tokens"]
            for value in providers.values()
        ),

        "total_output_tokens": sum(
            value["output_tokens"]
            for value in providers.values()
        ),

        "missing_usage_requests": sum(
            value["requests_with_missing_usage"]
            for value in providers.values()
        ),

        "by_provider_model": providers,
    }