import re
import unicodedata

from app.agent.state import Language


def normalize_text(text: str) -> str:

    text = unicodedata.normalize("NFKC", text)

    text = text.casefold().strip()

    return " ".join(text.split())


def normalize_language(language: str | None) -> Language:

    mapping = {
        "en": "en",
        "english": "en",
        "hi": "hi",
        "hindi": "hi",
        "hinglish": "hinglish",
        "ta": "ta",
        "tamil": "ta"
    }

    return mapping.get(
        (language or "").casefold(),
        "en"
    )


HINGLISH_WORDS = {
    "haan", "han", "nahi", "nahin", "sahi",
    "hai", "kal", "parso", "subah", "shaam",
    "dopahar", "karna", "kardo", "karo",
    "mujhe", "mera", "chahiye", "paisa",
    "paise", "bhej", "bhejna", "mat",
    "galat", "theek", "wala", "abhi"
}


ENGLISH_WORDS = {
    "please", "deliver", "tomorrow",
    "morning", "afternoon", "evening",
    "address", "wrong", "cancel", "order",
    "payment", "refund", "reschedule"
}


def detect_language(
    text: str,
    previous_language: str | None = None
) -> Language:

    text = normalize_text(text)

    # Tamil Unicode range
    if re.search(r"[\u0B80-\u0BFF]", text):
        return "ta"

    # Devanagari Unicode range
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"

    words = set(re.findall(r"[a-z]+", text))

    if words & HINGLISH_WORDS:
        return "hinglish"

    if words & ENGLISH_WORDS:
        return "en"

    return normalize_language(previous_language)