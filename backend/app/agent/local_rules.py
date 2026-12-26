import re

from app.agent.language import normalize_text

from app.agent.safety import normalize_utterance, extract_safe_signals

from app.agent.state import ModelIntent


LOCAL_INTENTS: dict[str, ModelIntent] = {

    # English
    "deliver tomorrow morning": "REATTEMPT",
    "deliver tomorrow evening": "REATTEMPT",
    "reschedule delivery": "REATTEMPT",
    "wrong address": "UPDATE_ADDRESS",
    "change address": "UPDATE_ADDRESS",
    "send payment link": "SWITCH_TO_PREPAID",
    "pay online": "SWITCH_TO_PREPAID",
    "i did not order this": "REFUSAL",
    "i don't want this order": "REFUSAL",

    # Hinglish
    "kal subah delivery karna": "REATTEMPT",
    "kal shaam delivery karna": "REATTEMPT",
    "mera address galat hai": "UPDATE_ADDRESS",
    "online payment karna hai": "SWITCH_TO_PREPAID",
    "mujhe order nahi chahiye": "REFUSAL",

    # Hindi
    "कल सुबह डिलीवरी करना": "REATTEMPT",
    "मेरा पता गलत है": "UPDATE_ADDRESS",
    "ऑनलाइन भुगतान करना है": "SWITCH_TO_PREPAID",
    "मुझे ऑर्डर नहीं चाहिए": "REFUSAL",

    # Tamil
    "நாளை காலை டெலிவரி செய்யுங்கள்": "REATTEMPT",
    "என் முகவரி தவறாக உள்ளது": "UPDATE_ADDRESS",
    "ஆன்லைனில் பணம் செலுத்த வேண்டும்": "SWITCH_TO_PREPAID",
    "எனக்கு ஆர்டர் வேண்டாம்": "REFUSAL"
}


# Positive payment requests only. A cash-related negation in a
# separate clause must not cancel an affirmative online-payment request.
POSITIVE_PAYMENT = re.compile(
    r"^(?:please\s+)?(?:"
    r"(?:can|could|may)\s+i\s+pay\s+online"
    r"|i\s+(?:want|would\s+like)\s+to\s+pay\s+online"
    r"|send(?:\s+me)?\s+(?:an?\s+|the\s+)?(?:upi|payment)\s+link"
    r"|(?:upi|payment)\s+link\s+(?:bhej\s*(?:do|dijiye)|bhejo)"
    r"|online\s+pay\s+kar\s+sakt[ai]\s+hoon"
    r"|क्या\s+मैं\s+ऑनलाइन\s+(?:भुगतान|पेमेंट)\s+कर\s+सकत[ाी]\s+हूँ"
    r"|ஆன்லைனில்\s+செலுத்தலாமா"
    r")(?:\s+(?:instead|please|now|kya|please\s+now))?$",
    re.IGNORECASE,
)


def explicit_payment_request(message: str) -> bool:
    clauses = [
        normalize_text(part)
        for part in re.split(r"[.!?,;।]+", message)
        if part.strip()
    ]
    # Don't interpret a negative payment clause or conflicting
    # cancellation as affirmative consent.
    for clause in clauses:
        signals = set(extract_safe_signals(clause))
        if (
            "refuse" in signals
            or (
                "prepaid" in signals
                and (
                    "negation" in signals
                    or re.search(
                        r"\b(?:don't|dont|never|cannot|can't|won't|mat)\b"
                        r"|मत|வேண்டாம்|இல்லை",
                        clause,
                    )
                )
            )
            or "refund" in clause
            or "discount" in clause
        ):
            return False

    return any(POSITIVE_PAYMENT.fullmatch(clause) for clause in clauses)


def detect_local_intent(
    message: str
) -> ModelIntent | None:

    normalized = normalize_utterance(message)

    exact = LOCAL_INTENTS.get(normalized)
    if exact:
        return exact

    if explicit_payment_request(message):
        return "SWITCH_TO_PREPAID"

    signals = set(extract_safe_signals(message))
    # Only short, explicit unrelated questions with no delivery cues.
    task_signals = {
        "deliver", "reschedule", "tomorrow", "day_after_tomorrow",
        "morning", "afternoon", "evening", "address", "landmark",
        "pincode", "prepaid", "cash", "refuse", "change",
    }
    if (
        "off_topic" in signals
        and not signals.intersection(task_signals)
        and (
            "?" in message
            or re.search(
                r"\b(?:recommend|batao|kaun)\b|कौन|யார்",
                normalized,
            )
        )
    ):
        return "OFF_TOPIC"

    return None