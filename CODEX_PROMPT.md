# Prompt for Codex (paste everything below the line)

---

You are working on **MissedCall Cloud**, a finalist at the Techfest IIT Bombay × AWS "Campus to Cloud" hackathon. The live demo is **tomorrow (17 Dec 2026)**, and every change must be safe and tested.

Users on any phone, including ₹1,000 keypad phones with no internet, send an SMS or give a missed call. AWS (API Gateway → ingest Lambda → SQS → worker Lambda → DynamoDB, Bedrock) replies with **exactly one SMS** (≤160 GSM-7 characters). Read `DEMO_DAY_PLAN.md` and `README.md` first.

## Repo and branch
- Repo: https://github.com/Shubhan9/MissedCall_Cloud
- Create your branch **`codex/worker-live-data`** from **`demo-day`**. Open a PR into `demo-day` when done. Never push to `main`.
- Another agent (Claude) is working on `demo-day` at the same time.

## File ownership (strict, to avoid merge conflicts)
You own:
- `src/worker/applets.py`
- new `src/worker/assistant.py`
- new `src/worker/schemes.json`
- new `tests/test_applets.py` and `tests/test_assistant.py`

In `src/worker/app.py` you may edit **only**:
- the `invoke_nova_micro` function, and
- the `else:` branch of the cache check, where `grounded_data` and `raw_llm_reply` are built.

Do **not** touch `src/ingest/*`, `template.yaml`, `frontend/*`, `src/worker/gsm_guard.py`, or the top of the per-record loop in `app.py`. That loop is where Claude adds SAFE/SOS and missed-call handling.

If you need a new environment variable or IAM permission, **do not edit `template.yaml`**. List it in your PR description under "Template changes needed". Claude is pre-adding these:
- `DATA_GOV_API_KEY`
- `GUARDRAIL_ID`
- `GUARDRAIL_VERSION`
- `ASSISTANT_MODEL_ID` (default `apac.amazon.nova-lite-v1:0`)
- `bedrock:InvokeModel`, `bedrock:ApplyGuardrail`

## Goal: no stub data anywhere. Real sources, or an honest "not available".

### Task 1: Live mandi prices (AGMARKNET, data.gov.in)
- **Current daily resource:** `9ef84268-d588-465a-a308-a864a43d0070`. It holds only today's records and fills during the day (about 230 records by morning). Fields are lowercase: `state`, `district`, `market`, `commodity`, `modal_price`, `arrival_date`. Filter by state with `filters[state.keyword]=Maharashtra`.
- **Historical resource:** `35985678-0d79-46b4-9ed6-6f13308a1d24`. It lags about a year (latest Lasalgaon onion is 03/11/2025). Fields are Capitalised: `Market`, `Commodity`, `Modal_Price`, `Arrival_Date`. Supports `sort[Arrival_Date]=desc`.
- Key: read `DATA_GOV_API_KEY`. For local testing, use data.gov.in's publicly documented sample key `579b464db66ec23bdd000001cdd3946e44ce4aad7209ff7b23ac571b`. Never hard-code it into the Lambda.
- Resolution order for, say, Onion at Lasalgaon:
  1. today, exact market
  2. today, same district (Nashik)
  3. today, same state
  4. today, any state; pick the cheapest 3 or the nearest, and document your choice
  5. the latest historical record for the exact market, **with its date**
- The reply **always** says which market and date it is. Example: `Onion: Lasalgaon no report today. Nashik-Pimpalgaon 16/12 Rs1850/qtl (min 1200 max 2100). Src AGMARKNET`
- **Delete `AGMARKNET_FALLBACKS`, the "Sample" fake prices.** On total failure, reply honestly with "price unavailable, try later".
- Commodity aliases: kanda/pyaz → Onion, tamatar → Tomato, batata/aloo → Potato, plus soybean, cotton, grapes, pomegranate. Market aliases for at least 10 big Maharashtra APMCs (Lasalgaon, Pimpalgaon, Pune, Vashi, Nashik, Solapur, Nagpur, Kolhapur, Ahmednagar, Jalgaon). Map each to its district for step 2.
- Timeout 4 s per call and at most 2 calls total (the Lambda timeout is 25 s). Cache TTL stays 6 h.

### Task 2: Weather (new intent, replaces RAIL and PANI as headline features)
- Open-Meteo, free, no key:
  - geocoding: `https://geocoding-api.open-meteo.com/v1/search?name=<place>&count=1&countryCode=IN`
  - forecast: `https://api.open-meteo.com/v1/forecast?latitude=..&longitude=..&daily=precipitation_probability_max,precipitation_sum,temperature_2m_max,temperature_2m_min&timezone=Asia/Kolkata&forecast_days=3`
- Commands: `MAUSAM <place>`, `HAVAMAN <place>`, `WEATHER <place>`. Missed-call shortcut 2 becomes `MAUSAM LASALGAON`.
- Reply example: `Lasalgaon: Tomorrow rain 70%, 12mm, 29/15C. Day after rain 10%. Spray/harvest advice: avoid tomorrow. Src Open-Meteo`. The advice must be a simple rule (rain prob ≥60% means avoid spraying), not invented.
- Cache TTL 3 h. The cache key includes the normalised place.

### Task 3: RAIL and PANI
There is no official live API. Keep the commands, but reply honestly in one line, pointing to the official source (as now). Remove them from HELP. Shortcut 3 is freed (Claude will map it). The new HELP reply (≤150 chars) should list: a price command (`KANDA LASALGAON`), a weather command (`MAUSAM NASHIK`), `ASK <question>`, and `SAFE ADD <number>` / `SOS`. Claude implements SAFE and SOS before routing, so `applets.py` never sees them.

### Task 4: Grounded "ask anything" assistant (the AWS differentiator)
Create `src/worker/assistant.py` exposing exactly:

```python
def answer_free_text(text: str, lang: str) -> dict:
    """Returns {"reply": str, "grounded": bool, "sources": [str], "tools_used": [str],
                "in_tokens": int, "out_tokens": int, "guardrail": "PASSED"|"BLOCKED"|"SKIPPED"}"""
```

- Use Bedrock **Converse with tool use**, model from `ASSISTANT_MODEL_ID`. Tools:
  - `get_mandi_price(commodity, market)` (Task 1)
  - `get_weather(place)` (Task 2)
  - `lookup_scheme(scheme_id)`, which reads `schemes.json`
- Input is Hinglish, Marathi in Latin script, Hindi/Marathi in Devanagari, or English. Reply in the same language and script as the user. Max 140 characters. Use "Rs", never "₹".
- **Grounding:** if `GUARDRAIL_ID` is set, call `bedrock-runtime.apply_guardrail` with a contextual grounding check. The grounding source is the tool results; the query is the user text. If it is blocked, or no tool returned data, reply: `Pakka mahiti nahi. Kisan Call Centre 1551 (free) var vichara.` (or the Hindi or English equivalent).
- If Bedrock fails for any reason, fall back to a deterministic keyword → `schemes.json` lookup, so the demo never breaks.
- In `app.py`, route the `ASK` intent (anything that isn't MANDI, WEATHER, RAIL, WATER, HELP or a scheme follow-up) through `answer_free_text`. Append `"BEDROCK"` and, when used, `"GUARDRAIL"` to `pipeline_steps`. Record tokens. Keep the GSM-7 guard as the final step.

### Task 5: `schemes.json`, verified official content
One entry per scheme:

```json
{"id","names":[aliases in English/Hindi/Marathi],"audience","summary_en","how_to_apply_en","helpline","official_url","last_verified":"2026-12-16"}
```

Cover:
- **Farmers:** PM-KISAN, PMFBY crop insurance, Kisan Credit Card, Kisan Call Centre 1551, Soil Health Card
- **Students:** National Scholarship Portal, MahaDBT
- **Women and elderly:** NSAP old-age, widow and disability pension; Maharashtra Sanjay Gandhi Niradhar Anudan Yojana and Shravanbal Seva; Ladki Bahin (only if you can verify the current status on the official site)
- **Ration:** NFSA entitlement, One Nation One Ration Card
- **Health:** Ayushman Bharat PM-JAY, 108 ambulance, 104, Tele-MANAS 14416
- **Safety helplines:** 112, 181, 14567 Elderline, 1098, 1930 cyber fraud

**Only include facts you verified on the official `.gov.in`/`.nic.in` page.** Amounts and eligibility must match the official page. If you can't verify a fact, leave it out. A wrong number in front of judges is worse than a missing one.

### Tests (required)
- `tests/test_applets.py`: mock `urllib` responses for every mandi fallback step, weather, and the alias parsing.
- `tests/test_assistant.py`: mock `boto3` Converse with tool use, guardrail blocked or passed, and the Bedrock exception falling back to deterministic.
- Every reply passes through `gsm_guard.sanitize_and_fit_sms` and stays 1 segment.
- Also run one **real** call each to data.gov.in and Open-Meteo, and paste the outputs into the PR description.
- Run `python -m pytest tests docs/gsm7_benchmarks.py`. All must pass.

## Definition of done
- PR into `demo-day` with green tests and no `Sample` or fake prices left in the code. Check with `grep -ri "sample\|fallback" src/worker`.
- The PR description lists the template changes needed and shows real API outputs.
- Commits are small and well described.
