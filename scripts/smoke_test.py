"""Send each demo query to a deployed stack and print the reply. Usage: python scripts/smoke_test.py <ApiEndpoint> [query ...]"""
import json, sys, time, urllib.request, uuid

API = sys.argv[1].rstrip("/")
session = uuid.uuid4().hex[:10]
QUERIES = sys.argv[2:] or [
    "HELP", "3", "उत्पन्नाचा दाखला कसा काढायचा", "jaat certificate kaise banaye", "naya ration card",
    "hava thane", "वागळे हवा", "soyabean msp", "हमीभाव कापूस", "कांदा भाव लासलगाव", "kal nashik mein baarish hogi kya",
    "Pension kaise milega?", "PM Kisan ka paisa kitna milta hai", "आयुष्मान कार्ड कसे काढायचे?",
    "who won the cricket match yesterday", "wagle pani nahi aaya", "PANI WAGLE", "central train late 20",
    "ALERT RAJASTHAN", "इशारा ठाणे", "ALERT 400601", "FRAUD", "mere paise kat gaye otp", "fraud 2027",
    "CHECK Bank KYC pending, account blocked today. Click bit.ly/kyc-upd",
    "Congratulations you WON Rs25 lakh in KBC lucky draw. Pay processing fee Rs4999. Call 9123456780", "ROJGAR",
    "रोजगार मजुरी केरळ", "RATION PHH 4", "RATION AAY", "PIN 422001", "FAKE UNI MAHARASHTRA",
    "is raja arabic university fake", "SAFE ADD 9876543210", "SOS near bus stand",
]

def post(text, channel="EMULATOR"):
    req = urllib.request.Request(f"{API}/webhook", method="POST", headers={"Content-Type": "application/json"},
        data=json.dumps({"text": text, "channel": channel, "lang": "auto", "session": session}).encode())
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)["trace_id"]

def trace(tid):
    for _ in range(40):
        time.sleep(0.75)
        with urllib.request.urlopen(f"{API}/traces?limit=50", timeout=15) as r:
            for t in json.load(r)["traces"]:
                if t["trace_id"] == tid:
                    return t
    return None

for q in QUERIES:
    t0 = time.time()
    t = trace(post(q))
    if not t:
        print(f"{q!r:42} NO TRACE"); continue
    steps = ",".join(s for s in t.get("pipeline_steps", []) if s not in ("API_GW", "SQS", "LAMBDA", "SMS_OUT"))
    print(f"{q!r:42} {time.time()-t0:4.1f}s {t['intent']:7} {t['segments']}seg tok={t['tokens']:<4} [{steps}]\n    -> {t['reply']}")
