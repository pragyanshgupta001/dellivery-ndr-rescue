const CHAT_COPY = {
  en: {
    title: "Dellivery Support",
    ai: "Automated delivery assistant",
    human: "Operations team",
    customer: "You",
    agent: "Delivery assistant",
    operator: "Support operator",
    placeholder: "Type your message...",
    send: "Send",
    sending: "Processing message...",
    stop: "Stop messages",
    stopConfirm:
      "Do you want to stop receiving delivery assistance messages?",
    closed: "Conversation closed",
    pending:
      "Your previous delivery request is awaiting confirmation from our delivery system.",
    optedOut:
      "You have opted out of delivery assistance messages.",
  },

  hi: {
    title: "Dellivery सहायता",
    ai: "स्वचालित डिलीवरी सहायक",
    human: "सहायता टीम",
    customer: "आप",
    agent: "डिलीवरी सहायक",
    operator: "सहायता कर्मचारी",
    placeholder: "अपना संदेश लिखें...",
    send: "भेजें",
    sending: "संदेश पर काम हो रहा है...",
    stop: "संदेश बंद करें",
    stopConfirm:
      "क्या आप डिलीवरी सहायता संदेश प्राप्त करना बंद करना चाहते हैं?",
    closed: "बातचीत समाप्त हो गई है",
    pending:
      "आपका पिछला डिलीवरी अनुरोध पुष्टि की प्रतीक्षा में है।",
    optedOut:
      "आपने डिलीवरी सहायता संदेश बंद कर दिए हैं।",
  },

  hinglish: {
    title: "Dellivery Support",
    ai: "Delivery assistant",
    human: "Support team",
    customer: "Aap",
    agent: "Delivery assistant",
    operator: "Support operator",
    placeholder: "Apna message likhein...",
    send: "Bhejein",
    sending: "Message process ho raha hai...",
    stop: "Messages band karein",
    stopConfirm:
      "Kya aap delivery assistance messages band karna chahte hain?",
    closed: "Conversation close ho gayi hai",
    pending:
      "Aapki pichli delivery request confirmation ka wait kar rahi hai.",
    optedOut:
      "Aapne delivery assistance messages band kar diye hain.",
  },

  ta: {
    title: "Dellivery உதவி",
    ai: "தானியங்கி டெலிவரி உதவியாளர்",
    human: "வாடிக்கையாளர் உதவிக் குழு",
    customer: "நீங்கள்",
    agent: "டெலிவரி உதவியாளர்",
    operator: "உதவிக் குழு உறுப்பினர்",
    placeholder: "உங்கள் செய்தியை எழுதுங்கள்...",
    send: "அனுப்பு",
    sending: "செய்தி செயலாக்கப்படுகிறது...",
    stop: "செய்திகளை நிறுத்து",
    stopConfirm:
      "டெலிவரி உதவி செய்திகளைப் பெறுவதை நிறுத்த விரும்புகிறீர்களா?",
    closed: "உரையாடல் முடிவடைந்தது",
    pending:
      "உங்கள் முந்தைய டெலிவரி கோரிக்கை உறுதிப்படுத்தப்பட காத்திருக்கிறது.",
    optedOut:
      "டெலிவரி உதவி செய்திகளை நிறுத்தியுள்ளீர்கள்.",
  },
};

export function getChatCopy(language) {
  return (
    CHAT_COPY[language] ||
    CHAT_COPY.en
  );
}