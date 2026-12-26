import math


def calculate_estimated_cost(
    usage_summary: dict,
    pricing: dict,
    correct_recovery_actions: int
) -> dict:

    known_cost = 0.0

    missing_pricing = []

    for model, usage in (
        usage_summary[
            "by_provider_model"
        ].items()
    ):

        rates = pricing.get(model)

        if rates is None:

            missing_pricing.append(model)

            continue

        input_rate = float(
            rates["input_per_million_inr"]
        )

        output_rate = float(
            rates["output_per_million_inr"]
        )

        if not all(
            math.isfinite(rate) and rate >= 0
            for rate in [input_rate, output_rate]
        ):

            raise ValueError(
                "Invalid provider pricing"
            )

        input_cost = (
            usage["input_tokens"]
            / 1_000_000
        ) * input_rate

        output_cost = (
            usage["output_tokens"]
            / 1_000_000
        ) * output_rate

        known_cost += (
            input_cost + output_cost
        )

    complete = (
        not missing_pricing
        and usage_summary[
            "missing_usage_requests"
        ] == 0
    )

    estimated_cost = (
        known_cost
        if complete
        else None
    )

    cost_per_recovery = None

    if (
        estimated_cost is not None
        and correct_recovery_actions > 0
    ):

        cost_per_recovery = (
            estimated_cost
            / correct_recovery_actions
        )

    return {
        "estimated_llm_cost_inr": (
            round(estimated_cost, 6)
            if estimated_cost is not None
            else None
        ),

        "known_partial_cost_inr": round(
            known_cost,
            6
        ),

        "estimated_cost_per_recovery_inr": (
            round(cost_per_recovery, 6)
            if cost_per_recovery is not None
            else None
        ),

        "missing_pricing_models": (
            missing_pricing
        ),

        "cost_estimate_complete": complete,

        "verified_deliveries": False,
    }