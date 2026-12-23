import asyncio

from app.agent.graph import (
    agent_graph,
    prepare_state
)

from app.agent.templates import get_opening_message


async def main():

    reason_code = "CUSTOMER_NOT_REACHABLE"

    language = "en"

    print("\nDellivery NDR Rescue - Agent Test\n")

    print(
        "Agent:",
        get_opening_message(
            reason_code,
            language
        )
    )

    while True:

        message = input("\nCustomer: ").strip()

        if message.lower() == "exit":
            break

        if not message:
            continue

        state = prepare_state(
            message=message,
            reason_code=reason_code,
            previous_language=language
        )

        result = await agent_graph.ainvoke(state)

        language = result["language"]

        print(
            "\nLanguage:",
            result["language"]
        )

        print(
            "Intent:",
            result["intent"]
        )

        print(
            "Safe signals:",
            result["signals"]
        )

        print(
            "Safe utterance:",
            result.get("safe_utterance", "")
        )

        print(
            "Classification source:",
            result["classification_source"]
        )

        if result["intent"] == "OPT_OUT":

            print(
                "Opt-out detected. Ending test session."
            )

            break


if __name__ == "__main__":

    asyncio.run(main())