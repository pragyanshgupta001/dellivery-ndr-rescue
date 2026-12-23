from app.agent.language import normalize_language


INTRO = {
    "en": "Hello! This is Dellivery delivery support.",

    "hi": "नमस्ते! यह Dellivery डिलीवरी सहायता सेवा है।",

    "hinglish": "Namaste! Main Dellivery delivery support se hoon.",

    "ta": "வணக்கம்! இது Dellivery டெலிவரி உதவி சேவை."
}


OPENING_MESSAGES = {

    "CUSTOMER_NOT_REACHABLE": {

        "en": (
            "We couldn't reach you during your delivery attempt. "
            "When would you like us to try again?"
        ),

        "hi": (
            "डिलीवरी के समय आपसे संपर्क नहीं हो पाया। "
            "हम दोबारा डिलीवरी कब करें?"
        ),

        "hinglish": (
            "Delivery ke waqt aapse contact nahi ho paya. "
            "Aap kab delivery chahenge?"
        ),

        "ta": (
            "டெலிவரியின் போது உங்களை தொடர்பு கொள்ள முடியவில்லை. "
            "மீண்டும் எப்போது டெலிவரி செய்யலாம்?"
        )
    },

    "ADDRESS_ISSUE": {

        "en": (
            "There seems to be an issue with your delivery address. "
            "Could you share the correct address and pincode?"
        ),

        "hi": (
            "आपके डिलीवरी पते में समस्या है। "
            "कृपया सही पता और पिन कोड बताएं।"
        ),

        "hinglish": (
            "Aapke delivery address mein problem hai. "
            "Please sahi address aur pincode bata dijiye."
        ),

        "ta": (
            "உங்கள் டெலிவரி முகவரியில் சிக்கல் உள்ளது. "
            "சரியான முகவரி மற்றும் அஞ்சல் குறியீட்டை தெரிவிக்கவும்."
        )
    },

    "FUTURE_DELIVERY_REQUESTED": {

        "en": (
            "You requested delivery at a later time. "
            "Which date and time slot would suit you?"
        ),

        "hi": (
            "आपने बाद में डिलीवरी करने को कहा था। "
            "कौन सी तारीख और समय आपके लिए सही रहेगा?"
        ),

        "hinglish": (
            "Aapne baad mein delivery karne ko kaha tha. "
            "Kaunsi date aur time slot convenient rahega?"
        ),

        "ta": (
            "வேறொரு நாளில் டெலிவரி செய்ய கேட்டிருந்தீர்கள். "
            "எந்த தேதி மற்றும் நேரம் வசதியாக இருக்கும்?"
        )
    },

    "CUSTOMER_REFUSED": {

        "en": (
            "Our records indicate that the delivery was refused. "
            "Would you still like to receive the order?"
        ),

        "hi": (
            "हमारे रिकॉर्ड के अनुसार डिलीवरी स्वीकार नहीं की गई थी। "
            "क्या आप अभी भी ऑर्डर प्राप्त करना चाहते हैं?"
        ),

        "hinglish": (
            "Humein pata chala ki delivery accept nahi hui thi. "
            "Kya aap abhi bhi order lena chahenge?"
        ),

        "ta": (
            "டெலிவரி ஏற்கப்படவில்லை என்று பதிவாகியுள்ளது. "
            "இன்னும் உங்கள் ஆர்டரைப் பெற விரும்புகிறீர்களா?"
        )
    },

    "COD_NOT_READY": {

        "en": (
            "Your order could not be delivered due to a payment issue. "
            "Would you prefer another delivery attempt or prepaid payment?"
        ),

        "hi": (
            "भुगतान संबंधी समस्या के कारण डिलीवरी नहीं हो सकी। "
            "क्या आप दोबारा डिलीवरी या ऑनलाइन भुगतान चाहेंगे?"
        ),

        "hinglish": (
            "Payment issue ki wajah se delivery nahi ho payi. "
            "Aap reattempt chahenge ya online payment karna chahenge?"
        ),

        "ta": (
            "பணம் செலுத்துவதில் ஏற்பட்ட சிக்கலால் டெலிவரி முடியவில்லை. "
            "மீண்டும் டெலிவரி வேண்டுமா அல்லது ஆன்லைனில் செலுத்த விரும்புகிறீர்களா?"
        )
    }
}


FALLBACK = {
    "en": "How can we help with your delivery?",

    "hi": "हम आपकी डिलीवरी में कैसे मदद कर सकते हैं?",

    "hinglish": "Hum aapki delivery mein kaise help kar sakte hain?",

    "ta": "உங்கள் டெலிவரிக்கு நாங்கள் எப்படி உதவலாம்?"
}


def get_opening_message(
    reason_code: str,
    language: str | None = None
) -> str:

    language = normalize_language(language)

    messages = OPENING_MESSAGES.get(
        reason_code,
        FALLBACK
    )

    return f"{INTRO[language]} {messages[language]}"