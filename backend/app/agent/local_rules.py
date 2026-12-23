from app.agent.language import normalize_text

from app.agent.safety import normalize_utterance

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


def detect_local_intent(
    message: str
) -> ModelIntent | None:

    normalized = normalize_utterance(message)

    return LOCAL_INTENTS.get(normalized)