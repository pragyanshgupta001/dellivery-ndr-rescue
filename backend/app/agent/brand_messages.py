"""Approved multilingual brand messages; never rewrite safety/confirmation text."""
from app.agent.templates import INTRO
from app.schemas.actions import ActionType

FRIENDLY = {
    "en": "Hello! Dellivery delivery support here. We're happy to help.",
    "hi": "नमस्ते! Dellivery डिलीवरी सहायता सेवा आपकी मदद के लिए है।",
    "hinglish": "Namaste! Dellivery support se hain. Aapki help karne ke liye yahan hain.",
    "ta": "வணக்கம்! Dellivery டெலிவரி உதவி சேவை உங்களுக்கு உதவத் தயாராக உள்ளது.",
}
CONCISE = {
    "en": "Dellivery delivery support.",
    "hi": "Dellivery डिलीवरी सहायता।",
    "hinglish": "Dellivery delivery support.",
    "ta": "Dellivery டெலிவரி உதவி.",
}
MENU = {
    "en": "We need your help with a failed delivery. Available options: {options}. Which would you prefer?",
    "hi": "आपकी डिलीवरी में सहायता चाहिए। उपलब्ध विकल्प: {options}। आप क्या चाहेंगे?",
    "hinglish": "Aapki delivery mein help chahiye. Available options: {options}. Aap kya chahenge?",
    "ta": "உங்கள் டெலிவரிக்கு உதவி தேவை. கிடைக்கும் விருப்பங்கள்: {options}. எதை விரும்புகிறீர்கள்?",
}
LABELS = {
    "en": ("reschedule delivery", "correct address", "pay online", "return order"),
    "hi": ("डिलीवरी का नया समय", "पता सुधारना", "ऑनलाइन भुगतान", "ऑर्डर वापस भेजना"),
    "hinglish": ("delivery reschedule", "address correction", "online payment", "order return"),
    "ta": ("டெலிவரி நேரத்தை மாற்றுதல்", "முகவரி திருத்தம்", "ஆன்லைன் பணம் செலுத்துதல்", "ஆர்டரை திருப்புதல்"),
}
ACTIONS = (
    ActionType.REATTEMPT, ActionType.UPDATE_ADDRESS,
    ActionType.SWITCH_TO_PREPAID, ActionType.CONFIRM_RTO,
)
HANDOFF = {
    "en": "An operations team member will help with this request. I have not made a new delivery change.",
    "hi": "इस अनुरोध में संचालन टीम आपकी सहायता करेगी। मैंने डिलीवरी में कोई नया बदलाव नहीं किया है।",
    "hinglish": "Is request mein ops team aapki help karegi. Maine delivery mein koi naya badlav nahi kiya hai.",
    "ta": "இந்த கோரிக்கைக்கு செயல்பாட்டுக் குழு உதவும். நான் டெலிவரியில் புதிய மாற்றம் எதுவும் செய்யவில்லை.",
}
GENERIC_REMINDER = {
    "en": "A quick reminder about your delivery. Would you like help with it?",
    "hi": "आपकी डिलीवरी के बारे में एक रिमाइंडर। क्या आपको सहायता चाहिए?",
    "hinglish": "Aapki delivery ka ek reminder. Kya aapko help chahiye?",
    "ta": "உங்கள் டெலிவரி குறித்த நினைவூட்டல். உதவி வேண்டுமா?",
}


def policy_handoff_message(language):
    return HANDOFF.get(language, HANDOFF["en"])


def brand_opening(policy, language, original):
    intro = INTRO.get(language, INTRO["en"])
    selected_intro = {
        "professional": INTRO,
        "friendly": FRIENDLY,
        "concise": CONCISE,
    }[policy.tone].get(language, intro)
    allowed = [policy.allows_action(action) for action in ACTIONS]
    if not any(allowed):
        return policy_handoff_message(language)
    if all(allowed):
        if original.startswith(intro):
            return selected_intro + original[len(intro):]
        return original
    options = ", ".join(
        label for label, enabled in zip(LABELS[language], allowed)
        if enabled
    )
    return f"{selected_intro} {MENU[language].format(options=options)}"

# Safety wording stays deterministic even when a brand restricts delivery options.
RESTRICTED_REFUND_REPLY = {
    "en": "I cannot authorize refunds or discounts. Our operations team can help with available delivery options.",
    "hi": "मैं रिफंड या छूट मंजूर नहीं कर सकता। उपलब्ध डिलीवरी विकल्पों में संचालन टीम सहायता करेगी।",
    "hinglish": "Main refund ya discount approve nahi kar sakta. Ops team available delivery options mein help karegi.",
    "ta": "பணத்தை திருப்பித் தரவோ தள்ளுபடி வழங்கவோ முடியாது. கிடைக்கும் டெலிவரி விருப்பங்களுக்கு செயல்பாட்டுக் குழு உதவும்.",
}
