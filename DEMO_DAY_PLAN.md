# MissedCall Cloud: Demo Day plan (17 Dec 2026)

Shared brief for everyone working today: humans, Claude, Codex. Read this before you touch code.

## 1. What actually exists (verified against the live stack on 16 Dec)

| Claim in README | Reality in code and on the live API |
|---|---|
| Live AGMARKNET mandi prices | No API key is set. Always returns the hard-coded "Sample 26/11/2026" price. |
| Rail delay alerts, next fast train | Always "Live suburban status unavailable". |
| Ward water timings and water-cut advisories | Always "No verified water notice". |
| Bedrock Nova Micro writes vernacular replies | Bedrock runs only when the "Test ₹ encoding" box is ticked. Normal replies are fixed strings. |
| Missed call (₹0) triggers a reply | Simulated in the browser only. Nothing listens for a real call. |
| Marathi and Hindi replies | The UI always sends `lang: "en"`. |
| Free-text questions | Keyword match. "ration card kaise banaye" returns a generic "Try ASK PM KISAN". |

What is genuinely good:
- Clean SAM IaC: API Gateway HTTP API, SQS with a DLQ, three arm64 Lambdas, single-table DynamoDB with TTL, S3 and CloudFront with OAC.
- Atomic per-number rate limit, HMAC-verified TextBee webhook, idempotent dispatch, masked phone numbers, private traces.
- GSM-7/UCS-2 guard is correct, and its tests pass.
- Real SMS round trip proven on two phones with TextBee.
- The browser handset and per-request AWS pipeline replay make a good live visual.

## 2. Judge scorecard (current state)

| Criterion | Weight | Score | Why |
|---|---|---|---|
| Bharat Impact | 30% | 5.5/10 | The problem is real, but 2 of 4 services answer "unavailable" and the third uses sample data. A judge will ask what a farmer gets today. |
| Working AWS Build | 25% | 7/10 | Live, well architected, IaC. Bedrock is decorative, though, and judges notice that. |
| Innovation | 25% | 5/10 | SMS info services already exist: Kisan Call Centre 1551, the government's mKisan SMS portal, Gram Vaani. The GSM-7 guard is a clever optimisation, not the headline. The "missed call" in the name isn't real. |
| Demo & Storytelling | 20% | 6/10 | Nice visual. Q&A risk is high because the README overclaims. |
| **Weighted** | | **~5.9/10** | Solid engineering, thin product. |

### Biggest risks for tomorrow
1. **Overclaiming.** AWS organisers have said publicly they are strengthening "technical verification of finalist claims". Source or cut every stat in the README that you can't back with a link: "TRAI Sept 21 2026 mandate", "710M", "36% sub-$100 contraction", "18 peer-reviewed papers", "-70.6% latency", "7.65M commuters with delay alerts". Make the README describe what runs.
2. **The demo can hit its own rate limit.** Every browser visitor shares one phone ID (`+910000000000`) with a 200/day cap (`src/ingest/app.py`, `DEMO_DAILY_LIMIT`). If the site gets traffic on demo day, the live demo returns HTTP 429. Raise the cap or key it per IP.
3. **The name promises a missed call, and the demo doesn't do one.**

## 2b. Problem evidence: numbers we can safely quote

| Claim | Number | Source | Strength |
|---|---|---|---|
| Phones are nearly universal | 94.2% of rural households own a phone | NSO CAMS 2022-23 (PIB) | Official |
| Internet use is not | ~710M Indians live under mobile broadband coverage but don't use mobile internet: 47% of the population, 36% of adults | GSMA Intelligence 2025, via Voice&Data | Strong. The README's 710M figure is real. Say "adults: 36%" to be precise. |
| Rural women lag | Rural women aged 15-49 who have ever used the internet: 24.6% (NFHS-5, 2019-21), 58.6% (NFHS-6, 2023-24) | NFHS via Dataful / BehanBox | Official survey, improving fast |
| Farmers are mostly small | 88% of operational holdings are 2 ha or less | RBI, citing Agri Census 2021-22 (provisional) | Official |
| Feature phones persist | ~30 crore feature-phone users, and 2G feature phone shipments up 3% in Q3 2026 | Digit (estimate); Counterpoint via secondary sites | Weak. Use with "estimated". |

Framing for stage: "Phones are universal, internet use isn't. We build for the floor, not the ceiling: whatever works on 100% of phones." The analogy: banks let you check your balance with a missed call. We do the same for public information.

## 3. What makes this stand out: the on-stage moment

Most of the 35 finalists will show a web app or a chatbot for smartphone users. Your edge is **zero internet**. Prove it live:

> Hold up a ₹1,000 keypad phone. Ask a judge to give a missed call to the number on screen from **their own phone**. Within seconds, an SMS arrives with today's live Lasalgaon onion price. Then text a free-form Marathi or Hinglish question and get a grounded answer with an official source. Meanwhile the screen shows that exact request moving through AWS.

Nobody else will have a judge's own phone in their demo.

## 4. Work plan (priority order, freeze deploys by ~11 pm tonight)

### P0: must do (about 3 hours)
1. **Real missed call.** Install MacroDroid (or Tasker) on the Android gateway phone. Trigger: *Call missed*. Action: *HTTP POST* to a new route, `POST /webhook/missedcall`, with a shared-secret header and `{caller, ts}`. The ingest Lambda checks the secret, sets `channel = MISSED_CALL`, and the reply goes out through TextBee. A missed call means: first-time caller gets the HELP menu, a known caller gets a refresh of their last topic (stored in DynamoDB).
2. **Demo-window allow-list.** The TextBee path only answers `TEXTBEE_TEST_PHONE` with a fixed command list. Add a `DEMO_OPEN_UNTIL` epoch parameter. Before that time, any Indian number is allowed with a limit of 5 a day, so a judge's phone works.
3. **Live mandi data.** Get a free data.gov.in API key (instant sign-up), deploy with `DataGovApiKey`, and confirm that Lasalgaon onion returns a dated live record. Keep the sample fallback, labelled.
4. **Fix the shared 200/day emulator cap** (risk 2).
5. **Truth pass on README, IDEA_BRIEF and BUILD_SUMMARY** (risk 1).

### P1: the AWS differentiator (about 4 to 6 hours, pick A first)
- **A. Grounded "ask anything" with Bedrock and Guardrails.** Free-form Hinglish, Marathi or English SMS goes to Bedrock (Nova Lite/Micro) with tool use: `get_mandi_price(commodity, market)` (live AGMARKNET) and `lookup_scheme(name)` (a curated JSON of about 8 schemes with official URLs and helplines: PM-KISAN, PMFBY crop insurance, Ayushman Bharat, ration card/ONORC, e-Shram, PM Awas, MahaDBT, Kisan Call Centre 1551). Run a **Bedrock Guardrails contextual grounding check**. If the answer isn't grounded, reply "Not sure. Call 1551 (free)". This is the best answer to the inevitable question, "How do you stop the AI lying to a farmer?" The reply comes back in the same language and passes through the GSM-7 guard.
- **B. Price alerts (push, not pull).** `ALERT KANDA LASALGAON 2500` stores a subscription in DynamoDB. An EventBridge Scheduler job runs a Lambda that checks AGMARKNET and sends an SMS when the modal price crosses the threshold. To demo it, set a threshold below today's price and the SMS fires on stage. Impact story: the farmer knows when to sell.
- **C. (only if time remains) Community reports** for water and rail: `REPORT PANI WARD 4 NONE`. Once 3 independent numbers report within 2 hours, it becomes the answer. This fills the two "unavailable" services.

### Deploy safety
- Tag the current commit `round1-submitted` before any change.
- Work on branch `demo-day`. Deploy to a **separate stack** first: `sam deploy --stack-name missedcall-cloud-dev`.
- Promote to the `missedcall-cloud` stack, which serves the submitted URL, only after the dev stack passes the demo script end to end.
- Freeze around 11 pm. Rehearse the morning of the 17th against prod.

## 5. Parallel split (to avoid edit conflicts)

| Owner | Scope | Files |
|---|---|---|
| Claude | P0.1, P0.2, P0.4 (ingest: missed-call route, demo window, rate limit) and P1.B alerts | `src/ingest/*`, new `src/alerts/*`, **sole owner of `template.yaml`** |
| Codex | P1.A Bedrock tool use, Guardrails and scheme KB in the worker | `src/worker/*`, new `src/worker/schemes.json`; send needed template changes to the template owner as a snippet |
| Humans | data.gov.in key, MacroDroid on the gateway phone, TextBee check, AWS CLI credentials, the README truth pass, the 3-minute script and rehearsal, bringing a keypad phone | docs, phone |
| Anyone, last | Frontend: language picker (actually send `mr-latn`/`hi-latn`), free-text input hint, show the Guardrails step in the pipeline | `frontend/src/*` |

## 6. Three-minute script (draft)

- **0:00–0:20 Hook.** Hold up the keypad phone. "No internet, no app. Yet this phone can now ask the cloud." Use one verified statistic only.
- **0:20–1:20 Live.** A judge gives a missed call, and a live mandi price SMS arrives. Then text "PM Kisan hafta kadhi yenar?" and a grounded Marathi answer arrives with its source.
- **1:20–2:10 How.** Show the pipeline trace for that exact request: API Gateway, SQS, Lambda, DynamoDB cache, Bedrock and Guardrails, GSM-7 guard, SMS. Explain one design decision: why one SMS segment matters, since ₹ in a message doubles its cost.
- **2:10–2:45 Impact and cost.** Cost per query is almost all SMS, and AWS cost per 1,000 queries is in paise. Path to scale: the SNS DLT route replaces the Android gateway.
- **2:45–3:00 Close.** Who you would pilot with next (one named mandi or gram panchayat).

## 7. Q&A prep
- How is this different from mKisan or Kisan Call Centre? (mKisan is a one-way broadcast and KCC is a voice queue. This is on-demand, conversational, available at any hour, and answers a missed call.)
- Who pays for the SMS, and what about DLT registration? (The service pays. 1 segment is about ₹0.18. The SNS DLT mode is already coded.)
- How do you stop hallucinations? (Tools only, Guardrails grounding check, otherwise refer to 1551.)
- Why SQS? (It absorbs bursts such as morning mandi hours, retries failures, and catches poison messages in the DLQ.)
- Does an Android gateway scale? (No. It is for the pilot only. Production uses SNS DLT or an Exotel/Plivo number.)
- Privacy? (Masked numbers, 7-day TTL on traces, no PII in public telemetry.)

---

## 8. Updated build list (replaces sections 4 and 5)

### New user groups: women, elderly, health, safety
Most of this is **content, not code**. It goes into the Bedrock scheme knowledge file (`src/worker/schemes.json`). Every entry needs an official URL and must be checked against the official site before demo:
- **Pension:** NSAP old-age, widow and disability pensions; Maharashtra Sanjay Gandhi Niradhar and Shravan Bal.
- **Ration:** NFSA entitlement, One Nation One Ration Card (ration in any state).
- **Health:** Ayushman Bharat PM-JAY (who qualifies, how to get the card), 108 ambulance, 104 health line, Tele-MANAS 14416.
- **Safety helplines:** 112 emergency, 181 women, 14567 Elderline, 1098 child, 1930 cyber fraud.

**One new code feature: SAFE (trusted-contact alert).**
- `SAFE ADD 98xxxxxxxx` stores up to 3 trusted contacts in DynamoDB.
- `SOS` (optionally `SOS near bus stand`) texts every contact: "<number> may need help. Call them now. Emergency: 112." It confirms to the user: "Alert sent to 2 contacts. Emergency: 112."
- Always say it is **not** an emergency service and always include 112. Feature phones have no GPS, so location is only what the user types.

### Build items, in order

| # | Item | Owner | AWS needs | Other needs | Est. |
|---|---|---|---|---|---|
| 1 | Real missed call (`POST /webhook/missedcall`, shared secret) | Claude | New API route on the existing Lambda | MacroDroid on the gateway Android phone; TextBee keys | 1.5 h |
| 2 | Demo window: any number, 5/day | Claude | New stack parameter | none | 30 min |
| 3 | Fix the shared 200/day emulator cap | Claude | none | none | 15 min |
| 4 | Live mandi prices | Human | Stack parameter | Free data.gov.in API key | 30 min |
| 5 | Bedrock "ask anything" with tools, Guardrails grounding and the scheme KB (farmers, students, pension, ration, health, safety) | Codex | Bedrock Nova Lite/Micro access in ap-south-1; `AWS::Bedrock::Guardrail`; IAM `bedrock:ApplyGuardrail` | Verified KB content | 4–5 h |
| 6 | SAFE / SOS trusted contacts | Claude | DynamoDB (existing table) | TextBee sends to contacts | 1.5 h |
| 7 | Price alerts (`ALERT KANDA LASALGAON 2500`) | Claude, if time | EventBridge Scheduler + one Lambda | none | 2–3 h |
| 8 | Frontend: language picker, buttons for new topics, Guardrails/SOS in the pipeline view | Last, anyone | S3 + CloudFront (existing) | none | 1–2 h |
| 9 | README truth pass, 3-minute script, rehearsal | Humans | none | A keypad phone and the gateway phone at the venue | 2 h |

Roadmap only, don't build: voice call-back read aloud with Amazon Polly for people who can't read (needs a phone number on Amazon Connect or Exotel), and SNS DLT production SMS.

### Deploy warning
`deploy.sh` runs `sam deploy` **without** the TextBee and data.gov.in parameters. On a stack update, parameters that aren't passed can fall back to the template defaults (empty), which would silently break the real-SMS path. Every deploy must pass every parameter through `--parameter-overrides` from a local, git-ignored `deploy.env`.

### Access checklist (ask the AWS account owner)
1. GitHub: add the team as collaborators (or we fork) so the `demo-day` branch can be pushed.
2. AWS: an IAM user or Identity Center login for this account in `ap-south-1`. AdministratorAccess is fine for the hackathon; revoke it afterwards. The person using it runs `aws configure` themselves. Never paste keys into chat.
3. Current secret values (they can't be read back from AWS): TextBee API key, device ID, webhook secret, test phone number. Put them in `deploy.env`.
4. Bedrock console, `ap-south-1`: confirm Amazon Nova Micro and Lite access is enabled.
5. Credits left and a budget alert set.
6. The gateway Android phone: who brings it, TextBee app signed in, charged, mobile data on, and the SIM's daily SMS limit (many prepaid plans cap at 100/day).

### Tools to install on the deploying laptop
AWS CLI v2, AWS SAM CLI, and **Python 3.12**. `sam build` checks for the exact runtime, and this laptop has 3.11.
