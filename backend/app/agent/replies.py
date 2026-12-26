from app.agent.language import normalize_language


LANGUAGE_INDEX = {
    "en": 0,
    "hi": 1,
    "hinglish": 2,
    "ta": 3
}


REPLIES = {

    "ask_date": (
        "Which date would you prefer for delivery?",

        "आप किस तारीख को डिलीवरी चाहते हैं?",

        "Aap kis date ko delivery chahenge?",

        "எந்த தேதியில் டெலிவரி வேண்டும்?"
    ),

    "ask_slot": (
        "Which slot suits you: morning, afternoon or evening?",

        "सुबह, दोपहर या शाम में कौन सा समय सही रहेगा?",

        "Morning, afternoon ya evening mein kaunsa slot sahi rahega?",

        "காலை, மதியம் அல்லது மாலை எது வசதியாக இருக்கும்?"
    ),

    "invalid_date": (
        "Please choose a date within the next three days, excluding Sunday.",

        "कृपया रविवार को छोड़कर अगले तीन दिनों के अंदर की तारीख चुनें।",

        "Please Sunday ko chhodkar agle teen din ke andar ki date chunen.",

        "ஞாயிற்றுக்கிழமை தவிர அடுத்த மூன்று நாட்களுக்குள் ஒரு தேதியைத் தேர்வு செய்யுங்கள்."
    ),

    "ask_address": (
        "Please share your corrected house number and street address.",

        "कृपया अपना सही मकान नंबर और पूरा पता बताएं।",

        "Please apna sahi house number aur address bata dijiye.",

        "சரியான வீட்டு எண் மற்றும் தெரு முகவரியைத் தெரிவிக்கவும்."
    ),

    "ask_city": (
        "Please tell me the city for this address.",

        "कृपया इस पते का शहर बताएं।",

        "Please is address ki city bata dijiye.",

        "இந்த முகவரிக்கான நகரத்தைத் தெரிவிக்கவும்."
    ),

    "ask_pincode": (
        "Please provide your six-digit pincode.",

        "कृपया अपना छह अंकों का पिन कोड बताएं।",

        "Please apna 6-digit pincode bata dijiye.",

        "உங்கள் ஆறு இலக்க அஞ்சல் குறியீட்டைத் தெரிவிக்கவும்."
    ),

    "invalid_pincode": (
        "That pincode is invalid or not serviceable. Please check and provide the correct pincode.",

        "यह पिन कोड मान्य नहीं है या यहाँ डिलीवरी उपलब्ध नहीं है। कृपया सही पिन कोड बताएं।",

        "Yeh pincode valid ya serviceable nahi hai. Please correct pincode bata dijiye.",

        "இந்த அஞ்சல் குறியீடு செல்லாது அல்லது டெலிவரி கிடைக்கவில்லை. சரியான குறியீட்டைத் தெரிவிக்கவும்."
    ),

    "confirm_reattempt": (
        "Please confirm: delivery on {date}, {slot} slot. Is that correct?",

        "कृपया पुष्टि करें: {date} को {slot} में डिलीवरी। क्या यह सही है?",

        "Please confirm karein: {date} ko {slot} slot mein delivery. Kya yeh sahi hai?",

        "உறுதிப்படுத்தவும்: {date}, {slot} நேரத்தில் டெலிவரி. சரியா?"
    ),

    "confirm_address": (
        "Please confirm this address: {address}. Is it correct?",

        "कृपया इस पते की पुष्टि करें: {address}। क्या यह सही है?",

        "Please yeh address confirm karein: {address}. Kya yeh sahi hai?",

        "இந்த முகவரியை உறுதிப்படுத்தவும்: {address}. சரியா?"
    ),

    "confirm_prepaid": (
        "Would you like to switch your COD order to prepaid payment? Please confirm.",

        "क्या आप अपना COD ऑर्डर ऑनलाइन भुगतान में बदलना चाहते हैं? कृपया पुष्टि करें।",

        "Kya aap apna COD order prepaid payment mein change karna chahte hain? Please confirm.",

        "COD ஆர்டரை முன்பணம் செலுத்தும் முறைக்கு மாற்ற விரும்புகிறீர்களா? உறுதிப்படுத்தவும்."
    ),

    "confirm_rto": (
        "You no longer want this shipment. Shall we return it to the sender? Please confirm.",

        "आप यह शिपमेंट नहीं चाहते। क्या इसे भेजने वाले को वापस कर दें? कृपया पुष्टि करें।",

        "Aap yeh shipment nahi chahte. Kya ise sender ko return kar dein? Please confirm.",

        "இந்தப் பார்சல் வேண்டாம் என்கிறீர்கள். அனுப்புநரிடம் திருப்பி அனுப்பலாமா? உறுதிப்படுத்தவும்."
    ),

    "ask_change": (
        "No problem. What would you like to change?",

        "कोई बात नहीं। आप क्या बदलना चाहते हैं?",

        "Koi baat nahi. Aap kya change karna chahenge?",

        "பரவாயில்லை. எதை மாற்ற விரும்புகிறீர்கள்?"
    ),

    "already_prepaid": (
        "This shipment is already prepaid. Would you like another delivery attempt?",

        "इस शिपमेंट का भुगतान पहले हो चुका है। क्या आप दोबारा डिलीवरी चाहते हैं?",

        "Yeh shipment already prepaid hai. Kya aap reattempt chahenge?",

        "இந்தப் பார்சலுக்கான பணம் ஏற்கனவே செலுத்தப்பட்டுள்ளது. மீண்டும் டெலிவரி வேண்டுமா?"
    ),

    "request_ready": (
        "Thank you for confirming. Your request is ready to be submitted.",

        "पुष्टि करने के लिए धन्यवाद। आपका अनुरोध भेजने के लिए तैयार है।",

        "Confirm karne ke liye dhanyavaad. Aapki request submit karne ke liye ready hai.",

        "உறுதிப்படுத்தியதற்கு நன்றி. உங்கள் கோரிக்கை சமர்ப்பிக்கத் தயாராக உள்ளது."
    ),

    "opt_out": (
        "Your request to stop messages has been noted.",

        "मैसेज बंद करने का आपका अनुरोध दर्ज कर लिया गया है।",

        "Messages band karne ki aapki request note kar li gayi hai.",

        "செய்திகளை நிறுத்தும் உங்கள் கோரிக்கை பதிவு செய்யப்பட்டுள்ளது."
    ),

    "abuse": (
        "Understood. We will end this conversation. If you need help, please contact delivery support. Thank you.",

        "समझ गए। हम यह बातचीत समाप्त करेंगे। सहायता के लिए डिलीवरी सपोर्ट से संपर्क करें। धन्यवाद।",

        "Samajh gaye. Hum yeh conversation yahin band karte hain. Help chahiye toh delivery support se contact karein. Dhanyavaad.",

        "புரிந்தது. இந்த உரையாடலை முடிக்கிறோம். உதவிக்கு டெலிவரி ஆதரவைத் தொடர்பு கொள்ளுங்கள். நன்றி."
    ),

    "no_promise": (
        "I cannot authorize refunds or discounts. I can help reschedule your delivery or arrange a return if you no longer want the order.",

        "मैं रिफंड या छूट मंजूर नहीं कर सकता। मैं डिलीवरी का नया समय तय करने या ऑर्डर नहीं चाहिए तो उसे वापस भेजने में मदद कर सकता हूँ।",

        "Main refund ya discount approve nahi kar sakta. Main delivery reschedule karne ya order nahi chahiye toh return mein help kar sakta hoon.",

        "பணத்தை திருப்பித் தரவோ தள்ளுபடி வழங்கவோ முடியாது. டெலிவரியை மறுதிட்டமிட அல்லது ஆர்டர் வேண்டாமெனில் திருப்பி அனுப்ப உதவ முடியும்."
    ),

    "redirect": (
        "I can help with rescheduling, address correction or delivery-related payment options. What would you prefer?",

        "मैं डिलीवरी का समय, पता या भुगतान का विकल्प बदलने में मदद कर सकता हूँ। आप क्या चाहेंगे?",

        "Main delivery date, address ya payment option mein help kar sakta hoon. Aap kya chahenge?",

        "டெலிவரி தேதி, முகவரி அல்லது பணம் செலுத்தும் முறையில் உதவ முடியும். எது வேண்டும்?"
    ),

    "handoff": (
        "I could not verify this request right now. Our support team will need to review it.",

        "अभी इस अनुरोध की पुष्टि नहीं हो सकी। हमारी सहायता टीम इसकी जाँच करेगी।",

        "Abhi request verify nahi ho payi. Support team ko ise check karna hoga.",

        "இப்போது கோரிக்கையைச் சரிபார்க்க முடியவில்லை. உதவிக் குழு பரிசீலிக்க வேண்டும்."
    )
}


SLOT_LABELS = {
    "morning": (
        "morning", "सुबह", "morning", "காலை"
    ),

    "afternoon": (
        "afternoon", "दोपहर",
        "afternoon", "மதியம்"
    ),

    "evening": (
        "evening", "शाम", "evening", "மாலை"
    )
}


def reply(
    key: str,
    language: str,
    **values
) -> str:

    language = normalize_language(language)

    index = LANGUAGE_INDEX[language]

    return REPLIES[key][index].format(
        **values
    )


def localized_slot(
    slot: str,
    language: str
) -> str:

    index = LANGUAGE_INDEX[
        normalize_language(language)
    ]

    return SLOT_LABELS[slot][index]

REPLIES.update({

    "success_reattempt": (
        "Your delivery reattempt request for {date}, {slot} slot has been accepted. Thank you!",

        "{date} को {slot} में दोबारा डिलीवरी का आपका अनुरोध स्वीकार कर लिया गया है। धन्यवाद!",

        "{date} ko {slot} slot mein delivery ki aapki request accept ho gayi hai. Dhanyavaad!",

        "{date}, {slot} நேரத்தில் மீண்டும் டெலிவரி செய்வதற்கான உங்கள் கோரிக்கை ஏற்கப்பட்டது. நன்றி!"
    ),

    "success_address": (
        "Your delivery address has been updated successfully. Thank you!",

        "आपका डिलीवरी पता सफलतापूर्वक अपडेट हो गया है। धन्यवाद!",

        "Aapka delivery address successfully update ho gaya hai. Dhanyavaad!",

        "உங்கள் டெலிவரி முகவரி வெற்றிகரமாக புதுப்பிக்கப்பட்டது. நன்றி!"
    ),

    "success_prepaid": (
        "Your request to switch to prepaid payment has been accepted. This is not confirmation of payment.",

        "ऑनलाइन भुगतान में बदलने का आपका अनुरोध स्वीकार कर लिया गया है। यह भुगतान की पुष्टि नहीं है।",

        "Prepaid payment mein switch karne ki request accept ho gayi hai. Yeh payment confirmation nahi hai.",

        "முன்பண முறைக்கு மாற்றும் உங்கள் கோரிக்கை ஏற்கப்பட்டது. இது பணம் செலுத்தியதற்கான உறுதிப்படுத்தல் அல்ல."
    ),

    "success_rto": (
        "Your request to return the shipment to the sender has been accepted. Thank you.",

        "शिपमेंट को भेजने वाले के पास वापस करने का आपका अनुरोध स्वीकार हो गया है। धन्यवाद।",

        "Shipment ko sender ke paas return karne ki aapki request accept ho gayi hai. Dhanyavaad.",

        "பார்சலை அனுப்புநரிடம் திருப்பி அனுப்பும் உங்கள் கோரிக்கை ஏற்கப்பட்டது. நன்றி."
    ),

    "execution_pending": (
        "Your request has been recorded, but I could not confirm the update yet. Our support team will need to check it.",

        "आपका अनुरोध दर्ज हो गया है, लेकिन अपडेट की पुष्टि अभी नहीं हो सकी है। हमारी सहायता टीम इसकी जाँच करेगी।",

        "Aapki request record ho gayi hai, lekin update abhi confirm nahi ho paya. Support team ko ise check karna hoga.",

        "உங்கள் கோரிக்கை பதிவு செய்யப்பட்டுள்ளது. ஆனால் புதுப்பிப்பை இன்னும் உறுதிப்படுத்த முடியவில்லை. உதவிக் குழு இதைச் சரிபார்க்க வேண்டும்."
    )
})