# MissedCall Cloud: 3-minute demo script

Demo Day, Techfest IIT Bombay, 17 Dec 2026. You get 3 minutes of demo, then 2 minutes of Q&A.

## Roles
- **A, the speaker.** Holds the keypad phone and does all the talking.
- **B, phones and screen.** Runs the laptop (browser handset with the AWS pipeline on the projector), the gateway Android phone, and the teammate phone that receives the SOS.

## On the projector
The browser handset (the CloudFront URL) shows the AWS pipeline on the right. A large-text sticky note or slide shows **the gateway phone number** and three commands: `KANDA LASALGAON`, `PM Kisan kaise milega?`, `SOS`.

---

## The script (≈420 spoken words)

### 0:00–0:25 · Hook
*(A holds up the keypad phone.)*

> "This is a ₹1,000 phone. No internet, no apps. India has about 710 million people who live under mobile signal but don't use mobile internet. That's GSMA's 2025 number. But almost every rural home has a phone: 94% in the government's own survey.
>
> So we asked: what if the cloud could answer **this** phone? No data, no app, not even a rupee to ask."

### 0:25–1:05 · Live: a missed call becomes a price
*(A gives a missed call from the keypad phone to the gateway number. While it rings and drops:)*

> "I just gave a missed call. Free for me. Indians already do this with banks to check a balance."

*(About 5–10 seconds later the SMS arrives. A reads it aloud and B holds the phone to the camera or the front row.)*

> "Today's onion price at Lasalgaon, from the government's AGMARKNET data, with the market and the date. The missed call repeats my last question, so a farmer gets the morning price with one tap. If Lasalgaon hasn't reported yet, it says so honestly and gives the median across every market that has."

### 1:05–1:45 · Live: a judge asks, in their own words
*(A turns to a judge.)*

> "Sir/Ma'am, could you text this number from your own phone, in Hindi or English, anything like *'PM Kisan kaise milega?'*"

*(Use PM-KISAN for the live question: it returned a sourced answer in the 16 Dec smoke test. Pension questions now get the verified NSAP entry, but it is generic, so don't lead with it.)*

*(While they type, B runs the same question on the browser handset so the projector shows the pipeline.)*

> "On screen is that same kind of request moving through AWS. API Gateway takes it, SQS queues it, Lambda handles it. Amazon Bedrock understands the Hinglish and can only answer by calling tools: live mandi prices, live weather, and our file of 23 official schemes and helplines. Then **Bedrock Guardrails** checks the answer against that data. If it isn't grounded, the user gets the right helpline instead of a made-up answer. Finally, our encoding guard keeps it to **one SMS**. A single rupee symbol would silently double the cost."

*(The judge's phone buzzes. Ask them to read it out.)*

### 1:45–2:25 · Live: safety, for when typing isn't safe
> "It isn't only farmers. Elderly people and women ask us about pensions, ration and Ayushman cards, but we also built this."

*(A gives 3 quick missed calls from the keypad phone, all within one minute. Wait at least 60 s after the price missed call before starting. B holds up the teammate's phone.)*

> "Earlier this phone saved a trusted contact with `SAFE ADD`. If she can't type, three missed calls within a minute alert her family: *'may need help, call now, dial 112.'* It works on any phone, and it always points to 112, because we're not an emergency service."

*(Teammate's phone buzzes and B shows it.)*

### 2:25–2:50 · Why AWS, and what it costs
> "It's all serverless in AWS Mumbai, one SAM template. The AWS cost per answer is under a paisa, and the SMS itself is the real cost, which is why we fight for one segment. The Android gateway is for the pilot. The production path, Amazon SNS with a registered DLT template, is already coded."

### 2:50–3:00 · Close
> "Farmers today. Tomorrow, any public information that fits in 160 characters, for anyone with a phone. MissedCall Cloud: the cloud, for the phone people already have. Thank you."

---

## Night-before checklist
- [ ] Deploy `demo-day` to the **live stack** (`STACK_NAME=missedcall-cloud`) with every TextBee setting filled in. Confirm `/health` works and the CloudFront page loads.
- [ ] `DEMO_OPEN_UNTIL` covers all of 17 Dec (`1797532140` = 17 Dec 23:59 IST).
- [ ] **Prime the keypad phone:** text `KANDA LASALGAON` once, so its missed call repeats the price. Then `SAFE ADD <teammate number>`.
- [ ] **Gateway phone:** TextBee signed in, MacroDroid *Call Missed → HTTP POST* tested, battery-saver **off**, mobile data on, charger packed. Check the SIM's daily SMS cap (often 100/day) and its balance.
- [ ] Run the whole script twice end to end and time it.
- [ ] **Warm the cache** about 10 minutes before going on stage by sending `KANDA LASALGAON` from the browser, so the first live reply is instant.
- [ ] **Record a backup video** of the full flow tonight, in case venue network fails.
- [ ] Bring a phone hotspot for the laptop and gateway phone; venue Wi-Fi is unreliable.

## If something fails on stage
| Failure | Say | Do |
|---|---|---|
| The SMS reply hasn't arrived after 15 s | "Mobile networks at a venue with a thousand phones. Here's the same request on AWS." | Run it on the browser handset and show the reply plus the pipeline. Keep talking; the SMS usually lands mid-sentence. |
| The judge's text doesn't arrive | "Let me send it from ours so you can see it." | Send the question from the keypad phone or the browser. |
| Bedrock is slow or failing | Nothing. The backup answers from the verified file automatically. | Carry on. |
| SOS isn't delivered | "Here's what the family receives." | Show the SOS step in the browser pipeline (`SOS` button). |
| Everything is down | "We recorded this run last night." | Play the backup video. |

---

## Q&A (2 minutes; keep each answer under 20 seconds)

**"Farmers have smartphones now. Why SMS?"**
Many do, and this works for them too. We build for the floor, not the ceiling. Shared family phones, empty data packs, weak signal in the field, and English portals behind logins all block access. SMS needs none of that, and the answer stays on the phone to reread.

**"How is this different from Kisan Call Centre or the government's SMS services?"**
Kisan Call Centre is a voice queue, and we point people to it when we're unsure. Government SMS services mostly push broadcasts. Ours is on demand, answers free-text questions with live data, works by missed call, and adds a safety alert.

**"How do you stop the AI giving wrong information?"**
Three layers. The model can only answer through tools (live prices, weather, a file of verified official facts). Bedrock Guardrails checks that the answer is grounded in what the tools returned. If either fails, the user gets a helpline, never a guess. If Bedrock is down, the reply comes straight from the verified file.

**"Who pays for the SMS? What does it cost?"**
The service pays; the user pays nothing for a missed call. AWS cost is under a paisa per answer and is recorded in every trace. The SMS dominates, so every reply is capped at one segment. In production we'd use Amazon SNS with a TRAI DLT-registered template, or a CSR, government or cooperative sponsor.

**"Does an Android gateway phone scale?"**
No, and we don't pretend it does. It's for the pilot. The production path, SNS with DLT, is already in the code behind a setting. Missed calls move to a telecom provider's missed-call number. Everything behind the webhook stays the same.

**"Why SQS? Why not call Lambda directly?"**
The gateway gets a reply in milliseconds while the slow work (government APIs, Bedrock) happens behind the queue. SQS absorbs morning mandi-hour bursts, retries failures, and parks bad messages in a dead-letter queue. Each SMS is answered exactly once even if it's delivered twice.

**"What happens if the mandi didn't report today?"**
The reply says so. It then gives the same district, then the state, then the median across every market reporting today with the range, always with market and date. We never show an old or invented price as today's.

**"What about rail and water? Your earlier version mentioned them."**
There's no official live feed for Mumbai suburban trains or ward water supply, so we don't invent one. Residents report instead: `WAGLE PANI NAHI` or `CENTRAL TRAIN LATE 20`. `PANI WAGLE` returns what neighbours reported, shown as confirmed only once 2 different phones agree, and always labelled unverified. Reports expire in hours, because a stale train time is worse than none.

**"What about SMS scams? Rural users get fake KYC and PM-KISAN messages."**
Forward the suspicious SMS to us, or send `CHECK` and the message. The reply names the warning signs, such as a link that isn't a .gov.in site, a request for an OTP, a block threat or a fee, and gives 1930. It never says a message is genuine, only what looks wrong. `FRAUD` covers the case after money is lost.

**"Is SOS a real emergency service?"**
No, and every reply says to call 112. It alerts up to three people the user chose. Three missed calls work for when typing is unsafe.

**"Privacy?"**
Numbers are masked in public traces, and traces expire after 7 days. Real-phone traces are kept out of the public feed. Trusted contacts are stored only to send the alert.

**"What would you do with one more month?"**
A pilot with one Nashik farmer group and one self-help group, measuring whether people complete the task and understand the one-SMS answer. Then a voice call-back read aloud with Amazon Polly in Marathi and Hindi, for people who can't read.

**"Which AWS services, and why each?"**
API Gateway for the webhooks. Lambda on arm64 for cheap compute. SQS with a DLQ for reliability. DynamoDB with TTL for cache, limits, contacts and traces. Bedrock Nova Lite with tool use, plus Guardrails for grounding. S3 and CloudFront for the demo. All in Mumbai, all in one SAM template.

## Numbers to have ready (all sourced in the README)
- **94.2%** of rural households have a phone (NSO 2022-23)
- **~710 million** people under mobile broadband coverage don't use mobile internet; that's 36% of adults (GSMA Intelligence 2025)
- **58.6%** of rural women have ever used the internet (NFHS-6), so about 4 in 10 still haven't
- **88%** of farm holdings are under 2 hectares (Agriculture Census 2021-22, provisional)
- **141** mandis reporting onion prices on the day we tested
- **415** unit tests
