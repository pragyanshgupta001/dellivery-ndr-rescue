import re

from datetime import date, timedelta

from app.agent.language import normalize_text

from app.agent.safety import contains_phrase

from app.agent.safety import (
    is_confirmation,
    is_rejection
)

from app.agent.local_rules import detect_local_intent


ADDRESS_LABELS = re.compile(
    r"(?P<pincode>"
    r"\b(?:pincode|pin\s*code|pin)\b"
    r"|पिन\s*कोड|அஞ்சல்\s*குறியீடு|பின்கோடு"
    r")"
    r"|(?P<city>\bcity\s*[:=]|शहर\s*[:=])"
    r"|(?P<landmark>"
    r"\blandmark\b|\bnear\b|के पास|அருகில்"
    r")",
    re.IGNORECASE
)


ADDRESS_PREFIX = re.compile(
    r"^(?:"
    r"(?:the\s+|my\s+)?address\s+(?:is\s+)?(?:wrong|incorrect)"
    r"[.!;:।]*\s*(?:it\s+is\b)?"
    r"|(?:house|flat|door)\s+(?:no\.?|number)\s+"
    r"(?:is\s+|was\s+)?missing[.!;:]*"
    r"|ghar\s+ka\s+number\s+(?:missing|galat)(?:\s+tha|\s+hai)?"
    r"|address\s+galat(?:\s+hai)?"
    r"|पता\s+गलत\s+है|முகவரி\s+தவறு"
    r"|(?:(?:my|new|correct|full)\s+)*address(?:\s+is)?"
    r"|(?:mera\s+)?(?:naya\s+|sahi\s+)?address(?:\s+hai)?"
    r"|मेरा\s+(?:सही\s+)?पता|என்\s+முகவரி"
    r")[\s:,.!;।-]*",
    re.IGNORECASE,
)

SUFFIX_LANDMARK = re.compile(
    r"(?P<separator>^|[,;])\s*"
    r"(?P<value>[^,;]+?)\s+"
    r"(?:ke\s+paas|के\s+पास|அருகில்)"
    r"(?=\s*[,;]|\s*$)",
    re.IGNORECASE,
)

PIN_CORRECTION = re.compile(
    r"(?:(?:sorry(?:,?\s+it\s+is)?|"
    r"माफ़\s+कीजिए|माफ\s+कीजिए|மன்னிக்கவும்)"
    r"[,\s]+)?"
    r"(?P<pin>[0-9]+)"
    r"(?:\s+(?:hai|है))?[.!।]?",
    re.IGNORECASE,
)


DAY_PHRASES = {

    "today": [
        "today", "aaj", "आज", "இன்று"
    ],

    "tomorrow": [
        "tomorrow", "kal", "कल",
        "நாளை", "naalai", "naalaiku", "kl"
    ],

    "day_after_tomorrow": [
        "day after tomorrow", "parso",
        "परसों", "परसों को",
        "நாளை மறுநாள்"
    ]
}


SLOT_PHRASES = {

    "morning": [
        "morning", "subah", "सुबह",
        "காலை", "kaalai", "kaalaila", "mrng"
    ],

    "afternoon": [
        "afternoon", "dopahar",
        "दोपहर", "மதியம்"
    ],

    "evening": [
        "evening", "shaam",
        "शाम", "மாலை", "maalai"
    ]
}


DAY_OFFSETS = {
    "today": 0,
    "tomorrow": 1,
    "day_after_tomorrow": 2
}


CORRECTION_PATTERN = re.compile(
    r"\b(not|no|nahi|nahin|instead|but)\b"
    r"|नहीं|लेकिन|இல்லை|ஆனால்"
)


def find_candidates(
    text: str,
    phrases: dict
) -> set[str]:

    candidates = set()

    for value, alternatives in phrases.items():

        for phrase in alternatives:

            if contains_phrase(text, phrase):

                candidates.add(value)

    return candidates


def choose_value(
    candidates: set[str],
    model_value: str | None,
    correction: bool = False
) -> str | None:

    if len(candidates) == 1:

        candidate = next(iter(candidates))

        # With a negation or correction, do not
        # override an equally uncertain model result.
        if correction and model_value != candidate:
            return None

        return candidate

    if len(candidates) > 1:

        # Use model interpretation only when there
        # is an explicit correction in the request.
        if correction and model_value in candidates:

            return model_value

        return None

    if model_value not in {None, "unknown"}:

        return model_value

    return None


def extract_schedule(
    message: str,
    today: date,
    model_day: str | None = None,
    model_slot: str | None = None
) -> dict:

    text = normalize_text(message)

    changes = {}

    correction = bool(
        CORRECTION_PATTERN.search(text)
    )

    # Remove the overlap between these phrases:
    # "day after tomorrow" and "tomorrow".
    relative_text = text

    for phrase in DAY_PHRASES["day_after_tomorrow"]:

        relative_text = relative_text.replace(
            phrase,
            " __day_after__ "
        )

    day_candidates = find_candidates(
        relative_text,
        DAY_PHRASES
    )

    if "__day_after__" in relative_text:

        day_candidates.add(
            "day_after_tomorrow"
        )

    iso_dates = re.findall(
        r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)",
        text
    )

    if iso_dates:

        unique_dates = set(iso_dates)

        if len(unique_dates) != 1 or correction:

            changes["date"] = None

        else:

            try:

                changes["date"] = date.fromisoformat(
                    iso_dates[0]
                ).isoformat()

            except ValueError:

                changes["date"] = None

    else:

        day = choose_value(
            day_candidates,
            model_day,
            correction
        )

        if day in DAY_OFFSETS:

            changes["date"] = (
                today + timedelta(
                    days=DAY_OFFSETS[day]
                )
            ).isoformat()

        elif day_candidates:

            changes["date"] = None

    slot_candidates = find_candidates(
        text,
        SLOT_PHRASES
    )

    slot = choose_value(
        slot_candidates,
        model_slot,
        correction
    )

    if slot in {
        "morning",
        "afternoon",
        "evening"
    }:

        changes["slot"] = slot

    elif slot_candidates:

        changes["slot"] = None

    return changes

def clean_address_part(value: str) -> str:

    return value.strip(" \n\t,:;=-")


def extract_address(
    message: str,
    expected_field: str | None = None
) -> dict:

    text = message.strip()

    changes = {}

    if not text:

        return changes

    if is_confirmation(text) or is_rejection(text):

        return changes

    # Do not treat known intent-only messages as
    # actual address information.
    if detect_local_intent(text) is not None:

        return changes

    # Reject obvious phone-number or email input
    # when collecting address information.
    if re.search(r"(?<!\d)\d{10,}(?!\d)", text):

        return changes

    if "@" in text:

        return changes

    if expected_field == "pincode":

        if re.fullmatch(r"[0-9]+", text):

            changes["pincode"] = text

            return changes

    if expected_field == "city":

        if re.fullmatch(r"[\w\s.-]+", text):

            changes["city"] = text

            return changes

    # Convert suffix landmarks to prefix form before splitting fields.
    text = SUFFIX_LANDMARK.sub(
        lambda match: (
            match.group("separator")
            + " landmark "
            + match.group("value").strip()
        ),
        text,
    )

    # Accept a standalone final pin after a comma, even if invalid.
    # Leave numeric validation to the resolver.
    if not re.search(
        r"\b(?:pincode|pin\s*code|pin)\b"
        r"|पिन\s*कोड|அஞ்சல்\s*குறியீடு|பின்கோடு",
        text,
        re.IGNORECASE,
    ):
        text = re.sub(
            r"([,;])\s*([0-9]{5,6})\s*[.!]?\s*$",
            r"\1 pincode \2",
            text,
        )

    matches = list(
        ADDRESS_LABELS.finditer(text)
    )

    head = (
        text[:matches[0].start()]
        if matches
        else text
    )

    for index, match in enumerate(matches):

        end = (
            matches[index + 1].start()
            if index + 1 < len(matches)
            else len(text)
        )

        value = clean_address_part(
            text[match.end():end]
        )

        field = match.lastgroup

        if field == "pincode":

            number = re.search(
                r"[0-9]+",
                value
            )

            changes["pincode"] = (
                number.group()
                if number
                else None
            )

        elif value:

            changes[field] = value

    # Extract an unlabelled six-digit pincode.
    if "pincode" not in changes:

        pincodes = re.findall(
            r"(?<!\d)[0-9]{6}(?!\d)",
            text
        )

        if len(set(pincodes)) == 1:

            changes["pincode"] = pincodes[0]

        elif len(set(pincodes)) > 1:

            changes["pincode"] = None

    pincode = changes.get("pincode")

    if pincode:

        head = re.sub(
            rf"(?<!\d){re.escape(pincode)}(?!\d)",
            "",
            head
        )

        if "landmark" in changes:

            changes["landmark"] = clean_address_part(
                changes["landmark"].replace(
                    pincode, ""
                )
            )

    # Some messages include two introductions, such as
    # "House number missing. Full address:".
    line1 = head.strip()
    for _ in range(3):
        cleaned = ADDRESS_PREFIX.sub("", line1)
        if cleaned == line1:
            break
        line1 = cleaned

    line1 = clean_address_part(line1)

    has_address_evidence = (
        bool(re.search(r"\d", line1))
        or head != ADDRESS_PREFIX.sub("", head)
        or expected_field == "line1"
    )

    if (
        has_address_evidence
        and len(line1) >= 3
        and not line1.isdigit()
        and normalize_text(line1) not in {
            "wrong", "incorrect", "galat"
        }
    ):

        changes["line1"] = line1

    return changes