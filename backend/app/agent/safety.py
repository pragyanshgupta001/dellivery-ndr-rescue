import re

from app.agent.language import normalize_text


STOP_PHRASES = {
    "stop",
    "stop please",
    "unsubscribe",
    "do not contact me",
    "don't contact me again",
    "stop messaging me",
    "मुझे मैसेज मत भेजो",
    "message mat karo",
    "stop bhejna band karo",
    "எனக்கு செய்தி அனுப்ப வேண்டாம்"
}


CONFIRMATION_PHRASES = {
    "yes",
    "yes correct",
    "correct",
    "yes please",
    "confirm",
    "haan",
    "han",
    "haan sahi hai",
    "theek hai",
    "हाँ",
    "हाँ सही है",
    "जी हाँ",
    "ஆம்",
    "ஆம் சரி",
    "சரி"
}


REJECTION_PHRASES = {
    "no",
    "nahi",
    "nahin",
    "नहीं",
    "இல்லை"
}


ABUSE_PHRASES = {
    "idiot",
    "stupid",
    "fuck off",
    "shut up",
    "stop wasting my time",
    "bewakoof",
    "बेवकूफ",
    "முட்டாள்",
    "idiots",
    "go to hell",
    "tum log bekaar",
    "dimaag mat khao",
    "pagal ho kya",
    "तुम लोग बेकार",
    "परेशान मत करो",
    "பயனற்றவர்கள்",
    "தொல்லை செய்யாதீர்கள்"
}


REFUND_PHRASES = {
    "refund",
    "discount",
    "cashback",
    "compensation",
    "paise wapas",
    "पैसे वापस",
    "தள்ளுபடி",
    "பணத்தை திரும்ப",
    "छूट",
    "रिफंड"
}


SIGNAL_PATTERNS = {
    "deliver": [
        "deliver", "delivery", "dubara",
        "bhej", "bhejna", "डिलीवरी",
        "दोबारा", "டெலிவரி"
    ],

    "reschedule": [
        "reschedule", "reattempt",
        "try again", "later", "baad mein",
        "बाद में", "மீண்டும்"
    ],

    "tomorrow": [
        "tomorrow", "kal", "कल",
        "நாளை"
    ],

    "day_after_tomorrow": [
        "day after tomorrow", "parso",
        "परसों", "நாளை மறுநாள்"
    ],

    "morning": [
        "morning", "subah", "सुबह",
        "காலை"
    ],

    "afternoon": [
        "afternoon", "dopahar", "दोपहर",
        "மதியம்"
    ],

    "evening": [
        "evening", "shaam", "शाम",
        "மாலை"
    ],

    "address": [
        "address", "pata", "पता",
        "முகவரி"
    ],

    "landmark": [
        "landmark", "near", "paas",
        "पास", "அருகில்"
    ],

    "pincode": [
        "pincode", "pin code",
        "postal code", "पिन कोड",
        "அஞ்சல் குறியீடு"
    ],

    "prepaid": [
        "prepaid", "upi",
        "pay online", "payment link",
        "online payment",
        "ऑनलाइन पेमेंट", "ஆன்லைன்",
        "online pay", "ऑनलाइन भुगतान",
        "ஆன்லைனில்", "செலுத்தலாமா"
    ],

    "cash": [
        "cash", "cod", "paisa",
        "paise", "नकद", "பணம்"
    ],

    "refuse": [
        "refuse", "cancel",
        "don't want", "do not want",
        "not ordered", "didn't order",
        "nahi chahiye",
        "नहीं चाहिए", "வேண்டாம்"
    ],

    "change": [
        "change", "instead", "wrong",
        "galat", "badal",
        "गलत", "மாற்ற"
    ],

    "negation": [
        "no", "not", "nahi",
        "nahin", "नहीं", "இல்லை"
    ],

    "off_topic": [
        "weather", "cricket",
        "movie", "joke", "politics",
        "match kaun", "मैच कौन", "மேட்ச் யார்",
        "good phone", "smartphone", "accha phone"
    ]
}

EXTRA_SAFE_WORDS = {
    # Common English words
    "i", "want", "please", "can", "you",
    "my", "the", "it", "me", "to",
    "and", "but", "is", "am", "was",
    "will", "when", "before", "after",
    "rather", "today", "now", "again",
    "need", "available", "busy", "home",
    "yes", "no", "correct", "sure",
    "order", "payment",

    # Common Hinglish words
    "bhai", "aap", "hum", "mujhe",
    "mera", "meri", "hai", "hoon",
    "kar", "karna", "karo", "dena",
    "dijiye", "mat", "abhi", "mein",
    "me", "nahi", "haan", "sahi",
    "theek", "bhejdo", "kl", "mrng",

    # Common Hindi words
    "मैं", "मुझे", "मेरा", "मेरी",
    "आप", "कृपया", "करना", "करें",
    "कर", "देना", "दीजिए", "है",
    "आज", "नहीं", "लेकिन", "भेजना",
    "भेज", "भेजें", "सही", "हाँ",

    # Common Tamil words
    "எனக்கு", "என்", "நான்",
    "நீங்கள்", "இன்று", "நாளை",
    "வேண்டும்", "வேண்டாம்",
    "செய்யுங்கள்", "அனுப்புங்கள்",
    "அனுப்பவும்", "சரி", "ஆம்",
    "இல்லை", "ஆனால்",

    # Common Romanized Tamil
    "naalai", "naalaiku", "kaalai",
    "kaalaila", "maalai", "anupunga",
    "venum", "vendam", "illa"
}


SAFE_WORDS = set(EXTRA_SAFE_WORDS)

def normalize_utterance(text: str) -> str:

    text = normalize_text(text)

    text = re.sub(r"[,!?;:.।]+", " ", text)

    return " ".join(text.split())

for phrases in SIGNAL_PATTERNS.values():

    for phrase in phrases:

        SAFE_WORDS.update(
            normalize_utterance(phrase).split()
        )


for phrase in CONFIRMATION_PHRASES:

    SAFE_WORDS.update(
        normalize_utterance(phrase).split()
    )


def project_safe_utterance(message: str) -> str:

    normalized = normalize_utterance(message)

    words = normalized.split()[:100]

    safe_parts = []

    for word in words:

        if word in SAFE_WORDS:

            safe_parts.append(word)

        else:

            # Never copy arbitrary unknown words.
            if not safe_parts or safe_parts[-1] != "[MASKED]":

                safe_parts.append("[MASKED]")

    if not any(
        part != "[MASKED]"
        for part in safe_parts
    ):
        return ""

    return " ".join(safe_parts)


def contains_phrase(text: str, phrase: str) -> bool:

    pattern = (
        r"(?<!\w)"
        + re.escape(phrase)
        + r"(?!\w)"
    )

    return re.search(pattern, text) is not None


def is_stop_request(text: str) -> bool:

    return normalize_utterance(text) in STOP_PHRASES


def is_confirmation(text: str) -> bool:

    return (
        normalize_utterance(text)
        in CONFIRMATION_PHRASES
    )


def is_rejection(text: str) -> bool:

    return (
        normalize_utterance(text)
        in REJECTION_PHRASES
    )


def detect_safety_intent(
    text: str,
    awaiting_confirmation: bool = False
) -> str | None:

    normalized = normalize_text(text)

    # Highest priority: opt-out.
    if is_stop_request(normalized):
        return "OPT_OUT"

    if any(
        contains_phrase(normalized, phrase)
        for phrase in ABUSE_PHRASES
    ):
        return "ABUSE"

    if any(
        contains_phrase(normalized, phrase)
        for phrase in REFUND_PHRASES
    ):
        return "REFUND_DISCOUNT"

    # Confirmation is only valid when a proposal exists.
    if awaiting_confirmation:

        if is_confirmation(normalized):
            return "CONFIRM"

        if is_rejection(normalized):
            return "CHANGE"

    return None


def extract_safe_signals(text: str) -> list[str]:

    normalized = normalize_text(text)

    matches = []

    for signal, phrases in SIGNAL_PATTERNS.items():

        for phrase in phrases:

            match = re.search(
                r"(?<!\w)"
                + re.escape(phrase)
                + r"(?!\w)",
                normalized
            )

            if match:
                matches.append(
                    (match.start(), signal)
                )

    matches.sort()

    signals = list(
        dict.fromkeys(
            signal for _, signal in matches
        )
    )

    # "Day after tomorrow" contains "tomorrow".
    # Avoid returning both from that phrase.
    if "day_after_tomorrow" in signals:

        signals = [
            signal for signal in signals
            if signal != "tomorrow"
        ]

    return signals