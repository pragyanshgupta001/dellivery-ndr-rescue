import argparse
import asyncio

from app.agent.graph import prepare_state

from app.agent.llm import (
    build_messages,
    call_gnani,
    call_groq
)


async def main(provider_name: str):

    state = prepare_state(
        message="Kal nahi parso shaam ko bhejdo",
        reason_code="CUSTOMER_NOT_REACHABLE"
    )

    messages = build_messages(state)

    providers = {
        "gnani": call_gnani,
        "groq": call_groq
    }

    try:

        result = await providers[provider_name](
            messages
        )

        print(f"Provider: {provider_name}")

        print("Status: SUCCESS")

        print(result.model_dump())

    except Exception as exc:

        print(f"Provider: {provider_name}")

        print("Status: FAILED")

        print(
            "Error type:",
            type(exc).__name__
        )


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "provider",
        choices=["gnani", "groq"]
    )

    args = parser.parse_args()

    asyncio.run(main(args.provider))