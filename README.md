# MissedCall Cloud

**Public information and a safety alert on any phone, with no internet and no app.**

> Techfest IIT Bombay × AWS, Campus to Cloud Hackathon 2026–27
> Live prototype: https://d2c7qf5fnxe561.cloudfront.net
> Region: AWS Asia Pacific (Mumbai), `ap-south-1`. Fully serverless and defined in AWS SAM.

Send an SMS, or just give a missed call, from any phone, including a ₹1,000 keypad phone with no data pack. AWS answers with **one SMS** containing:
- today's mandi price, from AGMARKNET on data.gov.in
- a 3-day weather forecast, from Open-Meteo
- an answer about a government scheme or helpline, grounded in official sources
- or an alert to the user's trusted contacts

---

## 1. The problem

Phones are nearly universal in India. Internet use is not.

| | | Source |
|---|---|---|
| Rural households with a phone | **94.2%** | NSO, Comprehensive Annual Modular Survey 2022-23 ([PIB](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2063571)) |
| People under mobile broadband coverage who don't use mobile internet | **~710 million**: 47% of the population, 36% of adults | GSMA Intelligence 2025 ([Voice&Data](https://www.voicendata.com/telecom/indias-mobile-internet-gap-leaves-710-million-people-offline-12553445)) |
| Rural women aged 15–49 who have ever used the internet | **24.6%** (NFHS-5, 2019-21), **58.6%** (NFHS-6, 2023-24) | NFHS, via [Dataful](https://insights.dataful.in/articles/womens-internet-use-nearly-doubles-but-access-gaps-remain) |
| Farm holdings of 2 hectares or less | **88%** | RBI, citing Agriculture Census 2021-22 (provisional) ([RBI](https://website.rbi.org.in/documents/87730/30842423/19thCDDeshmukhMemorialLecture28112024.pdf)) |

Owning a smartphone is also not the same as having one when you need it. The family smartphone is often shared, the data pack runs out, and the information sits in English-language portals behind logins. An SMS needs no app, no login and no data, and it stays on the phone to reread.

**We build for the floor, not the ceiling.** If it works on 100% of phones, it works for everyone. Indians already trust missed calls: banks have long offered balance checks by missed call. We do the same for public information.

## 2. What it does

| Send | Get back (one SMS) | Data |
|---|---|---|
| `KANDA LASALGAON`, `TOMATO PUNE` | Today's modal price with market and date. If that market hasn't reported yet, the nearest district or state market, or the median across all markets reporting today. | AGMARKNET (data.gov.in), live |
| `MAUSAM NASHIK` | Rain chance, rainfall and temperature for the next 2 days, with a simple spraying rule | Open-Meteo, live |
| Any question in Hinglish, Marathi or English, e.g. `pension kaise milega?` | A short answer with its official source, or "not sure, call <helpline>" | Amazon Bedrock with tools, checked by Bedrock Guardrails |
| `SAFE ADD 9876543210` | Saves up to 3 trusted contacts | DynamoDB |
| `SOS` or **3 missed calls within 2 minutes** | Texts every trusted contact: "may need help, call now, 112" | DynamoDB + SMS gateway |
| A **missed call** | Repeats your last price or weather query (new callers get HELP) | DynamoDB |
| `HELP` | The list of commands | |

The knowledge file (`src/worker/schemes.json`) covers 23 schemes and helplines. Each has its official URL and a `last_verified` date:
- **Farmers:** PM-KISAN, crop insurance (PMFBY), Kisan Credit Card, Soil Health Card, Kisan Call Centre 1551
- **Students:** National Scholarship Portal, MahaDBT
- **Elderly and women:** NSAP old-age, widow and disability pensions; Sanjay Gandhi Niradhar; Shravanbal
- **Ration:** NFSA, One Nation One Ration Card
- **Health:** Ayushman Bharat PM-JAY, 108, 104, Tele-MANAS 14416
- **Safety:** 112, 181, 14567, 1098, 1930

**What it does not do:** there is no official live API for Mumbai suburban trains or ward water supply. Those commands say so and point to the official source. SOS is **not** an emergency service: every SAFE/SOS reply points to 112.

## 3. Architecture

![AWS Services Architecture](docs/diagrams/aws-architecture-ap-south-1.jpg)

```
Phone ──SMS / missed call──► Android gateway (TextBee + MacroDroid) ──HTTPS──┐
Browser handset (CloudFront + S3) ──HTTPS───────────────────────────────────┤
                                                                            ▼
                     API Gateway (HTTP API) ─► Ingest Lambda ─► SQS (+ DLQ) ─► Worker Lambda
                                                   │                             │
                                       rate limits │                             ├─► DynamoDB: cache, contacts, traces
                                                   ▼                             ├─► data.gov.in / Open-Meteo
                                               DynamoDB                          ├─► Bedrock (Nova Lite, tool use)
                                                                                 ├─► Bedrock Guardrails (grounding)
                                                                                 └─► GSM-7 guard ─► SMS reply
```

| AWS service | Why |
|---|---|
| **API Gateway HTTP API** | One HTTPS entry for the browser, signed SMS webhooks and the missed-call webhook |
| **Lambda (arm64, Python 3.12)** | Ingest replies in milliseconds; the worker does the slow work; telemetry is read-only |
| **SQS + dead-letter queue** | Absorbs bursts (morning mandi hours), retries failures, isolates bad messages |
| **DynamoDB (single table, TTL)** | Reply cache (6 h prices, 3 h weather), daily rate limits, trusted contacts, missed-call patterns, 7-day traces |
| **Amazon Bedrock (Nova Lite)** | Understands free-text Hinglish/Marathi and calls tools: mandi price, weather, scheme lookup. Never answers from memory. |
| **Bedrock Guardrails** | Contextual grounding check: an answer not supported by the tool results is replaced with a helpline referral |
| **S3 + CloudFront (OAC)** | Public browser demo with no login |
| **CloudWatch Logs**, **AWS SAM** | Logging; the whole stack is one template |

### Engineering details
- **One SMS, always.** A single `₹` switches an SMS from GSM-7 (160 characters) to UCS-2 (70), doubling or tripling the billed segments. `src/worker/gsm_guard.py` replaces `₹` with `Rs`, normalises quotes and dashes, counts GSM-7 extension characters as 2, and caps every reply at one segment.
- **Abuse limits.** The browser is limited per IP and globally. Real numbers are limited per day, and SOS has its own bucket so it is never blocked. The browser can never choose which real number receives an SMS.
- **Idempotent delivery.** Each inbound SMS or missed call is answered once, even if SQS delivers it twice.
- **Privacy.** Public traces show masked numbers and expire after 7 days. Real-phone traces are kept separate from the public feed.

## 4. Cost

AWS cost per query is small: Lambda, SQS and DynamoDB are fractions of a paisa, and a Nova Lite call costs well under a paisa. The SMS itself dominates, which is why the one-segment guard matters. Exact per-query figures are recorded in each trace (`cost_inr`) and shown in the demo.

## 5. Run and deploy

```bash
# tests (227)
pip install boto3 pytest
cd tests && python -m pytest -q

# deploy: needs AWS CLI, SAM CLI and Python 3.12
cp deploy.env.example deploy.env   # fill in; git-ignored
bash deploy.sh                     # dev stack by default; prints the URLs
```

`deploy.sh` passes every parameter on every deploy, so a redeploy cannot silently wipe the SMS gateway settings.

### Connecting a real phone
- **SMS:** the TextBee app on an Android phone forwards incoming SMS to `POST /webhook/textbee` (HMAC-signed) and sends replies.
- **Missed calls:** on the same phone, MacroDroid's *Call Missed* trigger sends `POST /webhook/missedcall` with header `x-missedcall-secret` and body `{"caller": "<caller number>"}`.
- **Demo window:** `DEMO_OPEN_UNTIL` (epoch seconds) lets any Indian mobile use the service, with small daily limits, during the demo.
- **Production path:** replace the Android gateway with SNS and a TRAI DLT-registered template (`SMS_MODE=SNS_DLT`, already coded), and a missed-call number from a telecom provider.

## 6. Repository

```
template.yaml          AWS SAM: API, Lambdas, SQS, DynamoDB, Guardrail, S3, CloudFront
deploy.sh              build + deploy + frontend upload + cache invalidation
src/ingest/app.py      webhooks, signatures, rate limits, SQS enqueue
src/worker/app.py      routing, cache, SAFE/SOS, missed calls, dispatch, traces
src/worker/applets.py  AGMARKNET and Open-Meteo clients, command parsing
src/worker/assistant.py Bedrock tool use + Guardrails grounding
src/worker/schemes.json verified scheme and helpline facts
src/worker/safety.py   trusted contacts and SOS
src/worker/gsm_guard.py one-segment SMS guard
src/telemetry/app.py   /traces and /health
frontend/              React browser handset + live AWS pipeline view
tests/                 unit tests
```
