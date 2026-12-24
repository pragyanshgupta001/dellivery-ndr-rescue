import argparse
import asyncio

from app.agent.resolver import (
    ConversationResolver,
    start_conversation
)


async def fake_pincode_checker(
    pincode: str
) -> dict:

    valid = (
        len(pincode) == 6
        and pincode.isascii()
        and pincode.isdigit()
    )

    return {
        "pincode": pincode,

        "valid": valid,

        # Synthetic test behaviour only
        "serviceable": (
            valid
            and pincode != "202001"
        )
    }


async def main(
    reason_code: str,
    language: str
):

    resolver = ConversationResolver(
        pincode_checker=fake_pincode_checker
    )

    result = start_conversation(
        reason_code=reason_code,

        language=language,

        payment_mode="COD",

        address={
            "line1": "12 Example Street",

            "city": "Delhi",

            "pincode": "110033"
        }
    )

    state = result.state

    print("\nDellivery NDR Rescue")
    print("Conversation Test — No TMS Writes\n")

    for text in result.messages:

        print("Agent:", text)

    while True:

        message = input(
            "\nCustomer: "
        ).strip()

        if message.lower() == "exit":

            break

        result = await resolver.handle_turn(
            previous_state=state,

            message=message
        )

        state = result.state

        for text in result.messages:

            print("Agent:", text)

        print(
            "\nStage:",
            state.stage
        )

        print(
            "Proposal version:",
            state.proposal_version
        )

        print(
            "Active action:",
            state.active_action
        )

        print(
            "Classification source:",
            state.classification_source
        )

        if result.ready_action:

            print("\nACTION READY")

            print(
                "Action type:",
                result.ready_action.action_type.value
            )

            print(
                "Version:",
                result.ready_action.version
            )

            print(
                "No TMS write performed."
            )

        if state.stage in {
            "CLOSED",
            "OPTED_OUT",
            "HANDOFF"
        }:

            break


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--reason",

        default="CUSTOMER_NOT_REACHABLE",

        choices=[
            "CUSTOMER_NOT_REACHABLE",
            "ADDRESS_ISSUE",
            "FUTURE_DELIVERY_REQUESTED",
            "CUSTOMER_REFUSED",
            "COD_NOT_READY"
        ]
    )

    parser.add_argument(
        "--language",

        default="en",

        choices=[
            "en",
            "hi",
            "hinglish",
            "ta"
        ]
    )

    args = parser.parse_args()

    asyncio.run(
        main(
            args.reason,
            args.language
        )
    )