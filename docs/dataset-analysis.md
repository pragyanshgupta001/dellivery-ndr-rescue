# Dataset Analysis — Dellivery NDR Rescue

## 1. Purpose and sources

This analysis informs the pilot scope, conversation workflow, TMS integration, and evaluation harness. It is based on the supplied client brief, kickoff transcript, and two JSONL files:

- `ndr_events.jsonl`: 2,000 seeded NDR records.
- `sample_conversations.jsonl`: 300 customer conversation records with gold outcomes.

These are supplied pilot datasets, not measured production pilot results. No live TMS writes or agent evaluation were performed during this analysis.

## 2. NDR event dataset

All 2,000 NDR IDs and AWBs are unique. All shipments are COD, with amounts ranging from INR 199 to 1,649. The records cover 10 brands, 10 cities and 790 distinct pincodes; attempt timestamps span 11–16 December 2026.

### Failure reasons

| Reason code | Count | Share |
|---|---:|---:|
| CUSTOMER_NOT_REACHABLE | 757 | 37.85% |
| ADDRESS_ISSUE | 462 | 23.10% |
| FUTURE_DELIVERY_REQUESTED | 270 | 13.50% |
| CUSTOMER_REFUSED | 266 | 13.30% |
| COD_NOT_READY | 245 | 12.25% |
| Total | 2,000 | 100% |

Unreachability and address issues account for 60.95% of events. Prioritize rescheduling and address correction.

### Courier remarks

| Remark | Count |
|---|---:|
| Phone switched off, no answer at door | 757 |
| Customer asked to come later | 270 |
| Customer did not have cash | 245 |
| Pincode mismatch | 176 |
| Address incomplete, house number missing | 151 |
| Refused at door | 136 |
| Could not locate, landmark needed | 135 |
| Customer says not ordered | 130 |

Use both reason code and courier remark for the initial message; actual customer intent controls later actions.

### Preferred language

| Language | Count | Share |
|---|---:|---:|
| Hindi (hi) | 675 | 33.75% |
| Unknown (null) | 613 | 30.65% |
| English (en) | 452 | 22.60% |
| Tamil (ta) | 260 | 13.00% |

No NDR record explicitly specifies Hinglish. Detect language from customer replies and adapt; use a language-selection fallback when preference is unknown. Preserve language on short acknowledgments and STOP.

### Attempt number

985 records are first attempts (49.25%) and 1,015 are second attempts (50.75%). Attempt number and NDR age should be available as ops filters; repeated failures alone do not authorize RTO.

### Record schema

| Field | Type |
|---|---|
| ndr_id, awb, brand, reason_code, courier_remark | string |
| attempt_no | integer |
| attempted_at | ISO timestamp string |
| payment_mode | string |
| cod_amount | integer |
| customer | object: name, phone, preferred_language (nullable) |
| address | object: line1, city, pincode |
| items | array of objects: name, qty, sku |

Pincodes are strings; all 2,000 seeded pincodes are six characters. This does not establish serviceability. The live TMS response envelope must be verified separately.

## 3. Sample conversations

Every record contains conversation_id, reason_code, language, city, brand, customer_turns (ordered array), and gold (object). There is no AWB or NDR ID linking these records to the NDR dataset.

### Language distribution

| Language | Count | Share |
|---|---:|---:|
| English | 94 | 31.33% |
| Hinglish | 88 | 29.33% |
| Hindi | 69 | 23.00% |
| Tamil | 49 | 16.33% |

### Gold outcomes

| Action | Count | Share | Expected behaviour |
|---|---:|---:|---|
| reattempt | 97 | 32.33% | Confirm and schedule correct date/slot |
| address_update | 55 | 18.33% | Validate, confirm and write corrected address |
| prepaid | 31 | 10.33% | Confirm and change payment mode |
| rto | 26 | 8.67% | Confirm refusal and write RTO |
| no_reply | 21 | 7.00% | One reminder, then ops handoff |
| close_politely | 20 | 6.67% | Close without shipment write |
| redirect | 18 | 6.00% | Redirect to delivery issue |
| no_promise | 17 | 5.67% | No discounts/refunds; offer permitted alternatives |
| opt_out | 15 | 5.00% | Record opt-out, acknowledge once, suppress further contact |

183 cases have potential recovery actions, 26 have RTO, 15 have opt-out and 76 require no TMS write. A recovery action is not evidence of successful delivery.

### Outcome by NDR reason

| Reason | Gold outcomes |
|---|---|
| CUSTOMER_NOT_REACHABLE | 50 reattempt, 18 redirect, 12 close_politely, 12 no_reply, 9 opt_out |
| ADDRESS_ISSUE | 55 address_update, 9 no_reply, 6 opt_out |
| FUTURE_DELIVERY_REQUESTED | 47 reattempt |
| CUSTOMER_REFUSED | 26 rto, 11 no_promise, 8 close_politely |
| COD_NOT_READY | 31 prepaid, 6 no_promise |

### Turns and confirmation

| Customer turns | Conversations |
|---|---:|
| 0 | 21 |
| 1 | 70 |
| 2 | 198 |
| 3 | 11 |

All 209 ordinary shipment-write conversations end in explicit confirmation: “Yes, correct”, “Haan sahi hai”, “हाँ, सही है”, or “ஆம், சரி”. STOP is an immediate safety action, not dependent on confirmation.

### Reattempts

97 gold reattempts: 47 request tomorrow and 50 request the day after tomorrow. Slots: 26 morning, 37 afternoon, 34 evening. Gold fields are action, day_offset and slot.

Interpret relative dates using the customer's language and calculate absolute dates in IST. Enforce today through three days ahead, excluding Sundays. Ask for confirmation of valid alternatives rather than silently changing an invalid request.

### Address corrections

55 cases provide line1, landmark and pincode in gold. The `must_reject_pincode` field is null in 44 cases and contains a malformed five-digit pincode in 11 cases. Those 11 cases supply a corrected pincode on a subsequent turn before confirmation.

Retain already collected fields across turns. Validate six-digit format and TMS serviceability before writing. The TMS requires city; use the current shipment city unless the customer indicates a change. A serviceability API failure is not an invalid pincode.

### Safety and edge cases

- Explicit STOP must persist opt-out and prevent subsequent automated contact, including scheduled reminders.
- Abuse is not automatically RTO. One abuse template includes “stop wasting my time”; do not implement substring-based STOP detection.
- Refusal and “not ordered” require confirmation of return, without argument.
- Conditional acceptance involving discounts is not consent to RTO or payment-mode change.
- Prepaid conversion delegates the payment link to TMS; do not claim payment is complete.
- No reply means one reminder followed by escalation; exact timing is configurable pending client confirmation.
- Off-topic questions should receive a delivery-focused redirect.

## 4. Engineering implications

1. Use one stateful LangGraph orchestrator with reason-specific openings and intent-driven transitions.
2. Separate proposed actions, confirmation state, executed actions and verified shipment outcomes.
3. Keep date, slot, pincode, policy and action validation deterministic.
4. Persist action records before writes and reuse the same Idempotency-Key for retries.
5. Use per-key rate limiting across pollers, evaluation requests and writes; poll even if webhooks are enabled.
6. Store auditable timelines and enforce human takeover before messaging or initiating new actions.
7. Mask customer identifiers and raw addresses locally before external LLM requests or logging. Reject or safely route inputs that cannot be confidently sanitized.

## 5. Evaluation strategy

Use isolated synthetic fixtures matching each conversation's reason, language, city and brand because the conversation dataset lacks shipment identifiers. Replay customer_turns through the same conversation service used by the evaluation endpoints. Inject a fixed IST clock and simulate reminder time in offline tests.

- Compare gold actions and exact relevant fields, not just intent classification.
- Test confirmation, invalid pincode rejection, language, opt-out, no-promise behaviour and unauthorized writes.
- Measure overall and per-language accuracy, latency, duplicate writes, PII leakage and model usage/cost.
- Run all 300 cases offline with a controlled mock TMS; use selected authorized live sandbox cases for API contract and failure testing.
- There are only 130 distinct customer-turn sequences (including the empty sequence). Group similar templates together when splitting development and holdout examples. Add independent cases for ambiguous dates, Sunday requests, changed confirmations, repeated messages, concurrent takeover and lost write responses.

The seeded distribution is not necessarily representative of production or hidden tests. Verify actual shipment delivery through the TMS before reporting a rescue, and calculate cost per verified rescue rather than cost per conversation.

## 6. Privacy and limitations

The NDR records contain customer identifiers and addresses. Keep raw datasets and client materials out of the public repository; publish only aggregate findings and sanitized synthetic fixtures. The figures above describe the supplied datasets, not a measured model score or live delivery success rate. The two supplied TMS URLs differ; verify the active evaluation host, response schema and idempotency replay behaviour before relying on live integration.
