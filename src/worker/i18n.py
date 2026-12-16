"""Reply in the language the person typed in, for the answers that don't go through Bedrock.

detect() reads the message: Devanagari or Roman script, and Marathi or Hindi from common words
(aahe/hai, kay/kya, majhe/mere ...). With no telling words it uses the hint (the browser's language
picker), else English. Commands such as SOS, FRAUD or KANDA LASALGAON carry no language and stay English.

say() renders a template in that language. If the text would not fit one SMS (Devanagari allows only
70 characters), it falls back to the same language in Roman letters, then to English, so a reply is
never cut off. Every template keeps the numbers and helplines of the English original.
"""

from __future__ import annotations

import re
from typing import Any, Callable

from gsm_guard import measure_raw_sms

LANGS = ("en", "mr-latn", "hi-latn", "mr-deva", "hi-deva")
DEVANAGARI = re.compile(r"[ऀ-ॿ]")

MR_LATN = {"AAHE", "AHE", "AAHET", "AHET", "KAY", "KASA", "KASE", "KASHI", "KUTHE", "KADHI", "KITI", "MADHE",
           "MADHYE", "MAZA", "MAZE", "MAZI", "MAJHA", "MAJHE", "MAJHI", "MALA", "AMHI", "AMCHA", "AMCHYA", "AAMCHYA",
           "TUMHI", "GELE", "GELA", "GELI", "KATLE", "ZALE", "ZALA", "JHALA", "JHALE", "AALA", "AALE", "AALI",
           "VACHVA", "VACHAVA", "PAHIJE", "MILEL", "MILTE", "SANGA", "PATHVA", "NAKO", "HAMIBHAV", "DAKHLA",
           "KADHAYCHA", "MILNAR", "YENAR", "USHIR", "FASAVNUK"}
HI_LATN = {"HAI", "HAIN", "KYA", "KAISE", "KAISA", "KAISI", "KAHAN", "KAB", "KITNA", "KITNE", "MEIN", "MERA",
           "MERE", "MERI", "MUJHE", "HUM", "HAMARA", "HAMARE", "GAYE", "GAYA", "GAYI", "HUA", "HUE", "AAYA", "AAYE",
           "BACHAO", "CHAHIYE", "MILEGA", "MILTA", "MILTI", "BATAO", "BHEJO", "KARO", "NAHIN", "BANAYE", "BANWAYE",
           "BAARISH", "HOGI", "HOGA", "DHOKHA", "THAGI", "DER"}
MR_DEVA = {"आहे", "आहेत", "काय", "कसा", "कसे", "कशी", "कुठे", "कधी", "किती", "मध्ये", "माझा", "माझे", "माझी", "मला",
           "आमच्या", "गेले", "झाले", "नाही", "आला", "आले", "वाचवा", "पाहिजे", "मिळेल", "पाणी", "फसवणूक", "हमीभाव",
           "दाखला", "उशीर", "मदत"}
HI_DEVA = {"है", "हैं", "क्या", "कैसे", "कहाँ", "कब", "कितना", "में", "मेरा", "मेरे", "मुझे", "गए", "गया", "हुआ",
           "नहीं", "आया", "बचाओ", "चाहिए", "मिलेगा", "पानी", "धोखा", "ठगी", "मदद", "देर"}


def detect(text: str, hint: str | None = None) -> str:
    """Language for a fixed reply: en, mr-latn, hi-latn, mr-deva or hi-deva."""
    words = set(re.split(r"[\s,.;:!?/()\-]+", (text or "").upper()))
    if DEVANAGARI.search(text or ""):
        hi, mr = len(words & HI_DEVA), len(words & MR_DEVA) + (1 if "ळ" in text else 0)
        if hi > mr:
            return "hi-deva"
        if mr > hi:
            return "mr-deva"
        return "hi-deva" if (hint or "").startswith("hi") else "mr-deva"
    hi, mr = len(words & HI_LATN), len(words & MR_LATN)
    if mr > hi:
        return "mr-latn"
    if hi > mr:
        return "hi-latn"
    return hint if hint in LANGS else "en"


def fits_one_sms(text: str) -> bool:
    return measure_raw_sms(text + " -MCC")["segments"] == 1


def _chain(lang: str) -> list[str]:
    base = lang.split("-")[0]
    return list(dict.fromkeys([lang, f"{base}-latn" if base in ("mr", "hi") else "en", "en"]))


def say(key: str, lang: str, **values: Any) -> str:
    """Render TEXT[key] in lang, falling back (Roman, then English) when it would not fit one SMS.

    A value may be a function of the language, e.g. a list of warning signs that must be named in the
    same language as the sentence around them.
    """
    templates = TEXT[key]
    candidates = [code for code in _chain(lang) if code in templates]
    for code in candidates:
        rendered = templates[code].format(**{k: (v(code) if callable(v) else v) for k, v in values.items()})
        if fits_one_sms(rendered) or code == candidates[-1]:
            return rendered
    raise KeyError(key)  # unreachable: every key has an English template


def word(key: str, lang: str) -> str:
    """A short label in lang, falling back to Roman then English."""
    table = WORDS[key]
    return next(table[code] for code in _chain(lang) if code in table)


def labeller(keys: list[str], joiner: str = " + ") -> Callable[[str], str]:
    return lambda code: joiner.join(word(k, code) for k in keys)


# Labels used inside sentences. Roman-script Marathi and Hindi use plain GSM letters so a reply
# stays one 160-character SMS.
WORDS: dict[str, dict[str, str]] = {
    # scam warning signs
    "link": {"en": "link", "mr-latn": "sanshayaspad link", "hi-latn": "sandigdh link", "mr-deva": "लिंक",
             "hi-deva": "लिंक"},
    "app download": {"en": "app download", "mr-latn": "app install karayla sangto",
                     "hi-latn": "app install karne ko kehta", "mr-deva": "ॲप", "hi-deva": "ऐप"},
    "asks OTP/PIN": {"en": "asks OTP/PIN", "mr-latn": "OTP/PIN magto", "hi-latn": "OTP/PIN maangta",
                     "mr-deva": "OTP मागतो", "hi-deva": "OTP मांगता"},
    "block threat": {"en": "block threat", "mr-latn": "khate band chi dhamki", "hi-latn": "khata band ki dhamki",
                     "mr-deva": "बंदची धमकी", "hi-deva": "बंद की धमकी"},
    "prize/lottery": {"en": "prize/lottery", "mr-latn": "bakshis/lottery", "hi-latn": "inaam/lottery",
                      "mr-deva": "बक्षीस", "hi-deva": "इनाम"},
    "asks payment": {"en": "asks payment", "mr-latn": "paise magto", "hi-latn": "paise maangta",
                     "mr-deva": "पैसे मागतो", "hi-deva": "पैसे मांगता"},
    "urgency": {"en": "urgency", "mr-latn": "ghai karayla lavto", "hi-latn": "jaldbazi", "mr-deva": "घाई",
                "hi-deva": "जल्दी"},
    "call a number": {"en": "call a number", "mr-latn": "call karayla sangto", "hi-latn": "call karne ko kehta",
                      "mr-deva": "कॉल", "hi-deva": "कॉल"},
    "job/loan offer": {"en": "job/loan offer", "mr-latn": "naukri/karj offer", "hi-latn": "naukri/loan offer",
                       "mr-deva": "नोकरी/कर्ज", "hi-deva": "नौकरी/लोन"},
    # community report labels
    "WATER:NONE": {"en": "no water", "mr-latn": "pani nahi", "hi-latn": "pani nahi", "mr-deva": "पाणी नाही",
                   "hi-deva": "पानी नहीं"},
    "WATER:LOW": {"en": "low water", "mr-latn": "kami pani", "hi-latn": "kam pani", "mr-deva": "कमी पाणी",
                  "hi-deva": "कम पानी"},
    "WATER:DIRTY": {"en": "dirty water", "mr-latn": "ghaan pani", "hi-latn": "ganda pani", "mr-deva": "घाण पाणी",
                    "hi-deva": "गंदा पानी"},
    "WATER:OK": {"en": "water came", "mr-latn": "pani aale", "hi-latn": "pani aaya", "mr-deva": "पाणी आले",
                 "hi-deva": "पानी आया"},
    "TRAIN:CANCEL": {"en": "trains cancelled", "mr-latn": "gadya radd", "hi-latn": "trainen radd",
                     "mr-deva": "गाड्या रद्द", "hi-deva": "ट्रेन रद्द"},
    "TRAIN:LATE": {"en": "running late", "mr-latn": "ushirane", "hi-latn": "der se", "mr-deva": "उशिराने",
                   "hi-deva": "देरी से"},
    "TRAIN:OK": {"en": "running normally", "mr-latn": "velevar", "hi-latn": "samay par", "mr-deva": "वेळेवर",
                 "hi-deva": "समय पर"},
}

TEXT: dict[str, dict[str, str]] = {
    # ---------- scam check ----------
    "scam_likely": {
        "en": "LIKELY SCAM: {signs}. Don't click, reply, pay or share OTP. Banks & govt never ask OTP. Lost money? Call 1930",
        "mr-latn": "SCAM ASU SHAKTE: {signs}. Link dabu naka, paise bharu naka, OTP sangu naka. Bank/sarkar OTP magat nahi. Paise gele? 1930",
        "hi-latn": "SCAM HO SAKTA HAI: {signs}. Link na dabayein, paise na bhejein, OTP na batayein. Bank/sarkar OTP nahi mangte. Paise gaye? 1930",
        "mr-deva": "फसवणूक असू शकते: {signs}. लिंक/OTP/पैसे नको. 1930",
        "hi-deva": "धोखा संभव: {signs}. लिंक/OTP/पैसे नहीं. 1930",
    },
    "scam_careful": {
        "en": "BE CAREFUL: {signs}. Don't click links or pay. Check with your bank or office directly. Never share OTP. Fraud? 1930",
        "mr-latn": "SAVDHAN: {signs}. Link dabu naka, paise bharu naka. Thet bank/office la vichara. OTP kadhich sangu naka. Fasavnuk? 1930",
        "hi-latn": "SAVDHAN: {signs}. Link na dabayein, paise na bhejein. Seedhe bank/office se poochhein. OTP kabhi na batayein. Dhokha? 1930",
        "mr-deva": "सावधान: {signs}. लिंक/OTP/पैसे नको. 1930",
        "hi-deva": "सावधान: {signs}. लिंक/OTP/पैसे नहीं. 1930",
    },
    "scam_none": {
        "en": "No common scam sign found, but that doesn't mean it is genuine. Never share OTP/PIN or pay to claim money. Fraud? Call 1930",
        "mr-latn": "Nehmiche scam chinha sapadle nahi, pan he khare aahe asa nahi. OTP/PIN sangu naka, bakshisasathi paise bharu naka. Fasavnuk? 1930",
        "hi-latn": "Aam scam nishan nahi mila, par iska matlab asli hona nahi. OTP/PIN na batayein, inaam ke liye paise na bhejein. Dhokha? 1930",
        "mr-deva": "स्कॅमची खूण नाही, पण खात्री नाही. OTP सांगू नका. मदत 1930",
        "hi-deva": "स्कैम का निशान नहीं, पर पक्का नहीं. OTP न बताएं. मदद 1930",
    },
    # ---------- bank fraud (RBI) ----------
    "fraud_now": {
        "en": "Fraud debit? Call 1930 + your bank NOW. Reported in 3 working days & not your fault (no OTP shared) = zero loss. Bank credits in 10 days. Src RBI",
        "mr-latn": "Fasavnukicha debit? Lagech 1930 + bankela kalva. 3 kamkaji divsat kalavle & chuk tumchi nasel (OTP dila nahi) tar nuksan shunya. Src RBI",
        "hi-latn": "Dhokhe se paise kate? Turant 1930 + bank ko batayein. 3 kaamkaaji din mein bataya & galti aapki nahi (OTP nahi diya) to nuksan zero. Src RBI",
        "mr-deva": "फसवणूक? लगेच 1930 व बँकेला कळवा. 3 दिवसांत कळवल्यास नुकसान शून्य",
        "hi-deva": "धोखा? तुरंत 1930 व बैंक को बताएं. 3 दिन में बताने पर नुकसान 0",
    },
    "fraud_2027": {
        "en": "{prefix}Fraud debit? Tell bank + call 1930 within 5 days & if not your fault: zero loss. Loss up to Rs50k: 85% back, max Rs25,000. Src RBI",
        "mr-latn": "{prefix}Fasavnuk? 5 divsat bank + 1930 la kalva, chuk tumchi nasel tar nuksan shunya. Rs50k paryant: 85% parat, kamal Rs25,000. Src RBI",
        "hi-latn": "{prefix}Dhokha? 5 din mein bank + 1930 ko batayein, galti aapki nahi to nuksan zero. Rs50k tak: 85% wapas, adhiktam Rs25,000. Src RBI",
    },
    # ---------- SOS / trusted contacts ----------
    "sos_none": {
        "en": "No trusted contacts saved. Text SAFE ADD <number> first. In danger? Call 112 now.",
        "mr-latn": "Vishwasu number save nahi. Aadhi SAFE ADD <number> pathva. Dhoka asel tar lagech 112 la call kara.",
        "hi-latn": "Koi bharosemand number save nahi. Pehle SAFE ADD <number> bhejein. Khatra ho to turant 112 call karein.",
        "mr-deva": "विश्वासू नंबर नाही. आधी SAFE ADD <नंबर> पाठवा. धोका? 112",
        "hi-deva": "कोई भरोसेमंद नंबर नहीं. पहले SAFE ADD <नंबर> भेजें. खतरा? 112",
    },
    "sos_sent": {
        "en": "Alert sent to {n} trusted contact{plural}. If you are in danger call 112 now.",
        "mr-latn": "{n} vishwasu number var alert pathavla. Dhoka asel tar lagech 112 la call kara.",
        "hi-latn": "{n} bharosemand number par alert bheja. Khatra ho to turant 112 call karein.",
        "mr-deva": "{n} जणांना अलर्ट पाठवला. धोका असल्यास लगेच 112 ला कॉल करा.",
        "hi-deva": "{n} लोगों को अलर्ट भेजा. खतरा हो तो तुरंत 112 पर कॉल करें.",
    },
    "safe_saved": {
        "en": "Saved {number} ({k}/3). Text SOS or give 3 missed calls to alert them. Emergency: 112.",
        "mr-latn": "{number} save kela ({k}/3). SOS pathva kiva 1 minitat 3 missed call dya, tyanna alert jail. Emergency: 112.",
        "hi-latn": "{number} save kiya ({k}/3). SOS bhejein ya 1 minute mein 3 missed call dein, unhe alert jayega. Emergency: 112.",
        "mr-deva": "{number} सेव्ह ({k}/3). SOS किंवा 3 मिस्ड कॉल. आपत्काल 112",
        "hi-deva": "{number} सेव ({k}/3). SOS या 3 मिस्ड कॉल. आपात 112",
    },
    # ---------- community water / train reports ----------
    "report_thanks": {
        "en": "Thanks. Recorded {area}: {label}. {same} report{plural} in last {h}h. Others can text {check} to check.",
        "mr-latn": "Dhanyavad. {area}: {label} nond keli. Gelya {h} tasat {same} report. Itar {check} pathvun pahu shaktat.",
        "hi-latn": "Dhanyavaad. {area}: {label} darj kiya. Pichhle {h} ghante mein {same} report. Dusre {check} bhejkar dekh sakte hain.",
        "mr-deva": "धन्यवाद. {area}: {label} नोंद. तपासा: {check}",
        "hi-deva": "धन्यवाद. {area}: {label} दर्ज. देखें: {check}",
    },
    "report_which_area": {
        "en": "Which area? Send area name with your message, e.g. {example}.",
        "mr-latn": "Konta bhag? Sandeshasobat bhagache nav pathva, ud. {example}.",
        "hi-latn": "Kaunsa ilaka? Sandesh ke saath ilake ka naam bhejein, jaise {example}.",
        "mr-deva": "कोणता भाग? भागाचे नाव पाठवा, उदा. {example}",
        "hi-deva": "कौन सा इलाका? इलाके का नाम भेजें, जैसे {example}",
    },
    "status_none": {
        "en": "{area}: no reports in the last {h}h. Seeing a problem? Reply e.g. {example}. Unverified, from residents.",
        "mr-latn": "{area}: gelya {h} tasat report nahi. Samasya disli? Pathva, ud. {example}. Rahivashyanchi mahiti, tapasleli nahi.",
        "hi-latn": "{area}: pichhle {h} ghante mein koi report nahi. Dikkat dikhi? Bhejein, jaise {example}. Logon ki jankari, jaanchi nahi gayi.",
        "mr-deva": "{area}: {h} तासांत रिपोर्ट नाही. कळवा: {example}",
        "hi-deva": "{area}: {h} घंटे में रिपोर्ट नहीं. बताएं: {example}",
    },
    "status_confirmed": {
        "en": "{area}: {label}, reported by {count} people (latest {time}). Unverified, from residents.",
        "mr-latn": "{area}: {label}, {count} lokanni kalavle (shevtache {time}). Rahivashyanchi mahiti, tapasleli nahi.",
        "hi-latn": "{area}: {label}, {count} logon ne bataya (aakhri {time}). Logon ki jankari, jaanchi nahi gayi.",
        "mr-deva": "{area}: {label}, {count} जणांनी कळवले ({time}). अपुष्ट",
        "hi-deva": "{area}: {label}, {count} लोगों ने बताया ({time}). अपुष्ट",
    },
    "status_single": {
        "en": "{area}: 1 person reported {label} at {time}, not yet confirmed. Same for you? Reply to confirm.",
        "mr-latn": "{area}: 1 vyaktine {time} la {label} kalavle, ajun pushti nahi. Tumhalahi asa? Reply karun pushti kara.",
        "hi-latn": "{area}: 1 vyakti ne {time} par {label} bataya, abhi pushti nahi. Aapke saath bhi? Reply karke pushti karein.",
        "mr-deva": "{area}: 1 जणाने {label} कळवले ({time}). अपुष्ट",
        "hi-deva": "{area}: 1 व्यक्ति ने {label} बताया ({time}). अपुष्ट",
    },
    "late_minutes": {
        "en": "{m} min late", "mr-latn": "{m} min ushir", "hi-latn": "{m} min der",
        "mr-deva": "{m} मिनिटे उशीर", "hi-deva": "{m} मिनट देरी",
    },
    "late_about": {
        "en": "running ~{m} min late", "mr-latn": "~{m} min ushirane", "hi-latn": "~{m} min der se",
        "mr-deva": "~{m} मिनिटे उशीर", "hi-deva": "~{m} मिनट देरी",
    },
    # ---------- MSP ----------
    "msp": {
        "en": "MSP {season} {name}: {prices}/qtl. Govt minimum support price. Src {source}",
        "mr-latn": "Hamibhav {season} {name}: {prices}/quintal. Sarkari kiman adharbhut kimmat. Src {source}",
        "hi-latn": "MSP {season} {name}: {prices}/quintal. Sarkari nyuntam samarthan mulya. Src {source}",
        "mr-deva": "हमीभाव {name}: {prices}/क्विंटल. स्रोत {source}",
        "hi-deva": "MSP {name}: {prices}/क्विंटल. स्रोत {source}",
    },
    "msp_which_crop": {
        "en": "MSP: send crop name, e.g. MSP SOYABEAN, MSP KAPUS, MSP TUR, MSP GAHU, MSP HARBHARA. Src: Govt of India",
        "mr-latn": "Hamibhav: pikache nav pathva, ud. MSP SOYABEAN, MSP KAPUS, MSP TUR, MSP GAHU, MSP HARBHARA. Src: Bharat Sarkar",
        "hi-latn": "MSP: fasal ka naam bhejein, jaise MSP SOYABEAN, MSP KAPAS, MSP TUR, MSP GEHU, MSP CHANA. Src: Bharat Sarkar",
        "mr-deva": "हमीभाव: पिकाचे नाव पाठवा, उदा. MSP सोयाबीन",
        "hi-deva": "MSP: फसल का नाम भेजें, जैसे MSP सोयाबीन",
    },
}

FRAUD_2027_PREFIX = {"en": "From 1 Jan 2027: ", "mr-latn": "1 Jan 2027 pasun: ", "hi-latn": "1 Jan 2027 se: "}
