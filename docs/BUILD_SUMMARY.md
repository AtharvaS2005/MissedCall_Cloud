# MissedCall Cloud
## Build summary

Campus to Cloud Hackathon · Techfest, IIT Bombay · Demo Day, 17 December 2026

### What we built
A serverless backend in AWS Mumbai (`ap-south-1`) answers SMS and missed calls from any phone with one SMS. A public browser handset on CloudFront lets anyone try it and watch each request's path through AWS. A real Android phone (TextBee for SMS, MacroDroid for missed calls) connects real handsets.

### AWS services and why
- **API Gateway HTTP API:** entry point for the browser, HMAC-signed SMS webhooks, a secret-protected missed-call webhook, health and traces.
- **AWS Lambda (arm64, Python 3.12):**
  - Ingest validates the request, applies daily limits and queues it in milliseconds.
  - The worker does the slow work.
  - Telemetry is read-only.
- **Amazon SQS + dead-letter queue:** decouples a fast reply to the gateway from slow work, absorbs bursts, and retries.
- **Amazon DynamoDB (single table, TTL):**
  - reply cache (6 h prices, 3 h weather)
  - per-number, per-IP and SOS rate limits
  - trusted contacts, missed-call patterns, last query per caller
  - 7-day execution traces
- **Amazon Bedrock (Nova Lite, Converse with tool use):** understands free-text Hinglish, Marathi or English and calls tools (`get_mandi_price`, `get_weather`, `lookup_scheme`). It is instructed to answer only from tool results.
- **Amazon Bedrock Guardrails:** a contextual grounding check compares the answer with the tool results. Ungrounded answers become a helpline referral.
- **Amazon S3 + CloudFront (OAC):** the browser demo, with no login.
- **CloudWatch Logs and AWS SAM:** logging; the whole stack is one template, deployed with `deploy.sh`.

### Data sources
- **AGMARKNET daily prices (data.gov.in), live.** If the requested market has not reported today, the reply says so and gives the nearest district or state market, or the national median with its range.
- **Open-Meteo forecast and geocoding, live.**
- **23 schemes and helplines** in `schemes.json`, each with its official URL and verification date.

### Development process
1. Built the request path (API Gateway → Lambda → SQS → Lambda → DynamoDB) and the one-segment GSM-7 guard. Verified a real SMS round trip on two phones through TextBee.
2. Replaced bundled sample prices with live AGMARKNET data plus honest fallbacks. Added weather.
3. Added the Bedrock tool-use assistant, the verified scheme file and the Guardrails grounding check, with a deterministic fallback if Bedrock is unavailable.
4. Added real missed calls, the trusted-contact SOS, per-IP limits and a demo window for judges' phones.
5. Wrote 227 unit tests: mandi fallbacks, weather, assistant and guardrail paths, rate limits, SOS, and one-segment replies.

### Scope and honesty
- There is no official live API for Mumbai suburban trains or ward water supply. Those commands say so.
- SOS is not an emergency service; every reply points to 112.
- The Android gateway is for the pilot. The production route (SNS with a TRAI DLT template) is coded but not registered.

### Links
- [Live prototype](https://d2c7qf5fnxe561.cloudfront.net/)
- [Code repository](https://github.com/manishraje28/MissedCall_Cloud)
