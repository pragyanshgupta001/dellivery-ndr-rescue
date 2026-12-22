# Discovery Note — Dellivery NDR Rescue
## 1. Problem and current workflow
Dellivery serves approximately 2,000 D2C brands. Around 18% of COD shipments fail on the first delivery attempt. Each failed shipment that becomes an RTO costs the brand ₹150–₹200 in two-way freight.

The current 40-person NDR desk manually contacts customers using spreadsheet-based workflows, reaching approximately 35% of them. Delayed communication and manual TMS updates contribute to avoidable returns.
## 2. Users and stakeholders
- Customers: Need convenient, multilingual delivery recovery.
- NDR operators: Need automated outreach, conversation visibility and manual takeover.
- Operations managers: Need measurable recovery performance and cost visibility.
- Delivery partners: Need accurate address and rescheduling information.
- D2C brands: Need reduced RTO costs without unauthorized commercial promises.
## 3. Dataset findings
Analysis of 2,000 NDR events identified five failure categories. Customer unreachability accounts for 37.85%, address issues 23.10%, future delivery requests 13.50%, refusal 13.30%, and COD unavailability 12.25%.

Additionally, 30.65% of shipments have no recorded language preference. The 300 sample conversations cover four languages and nine expected outcomes, including opt-out, abuse, prohibited promises and non-response.
## 4. Proposed solution and scope
Build a stateful multilingual AI recovery agent using FastAPI and LangGraph, connected to the TMS sandbox and a WhatsApp-style web chat.

The pilot will support:
- NDR ingestion through reliable paginated polling.
- English, Hindi, Hinglish and Tamil conversations.
- Confirmed re-attempt scheduling, address correction, landmark collection, prepaid conversion and RTO.
- Pincode validation and serviceability checks.
- One reminder followed by human escalation.
- Idempotent TMS write-back and shipment timelines.
- Operations console with filters, metrics and human takeover.
- PII masking, opt-out enforcement and prohibited-promise safeguards.
- Automated evaluation using the supplied conversations.
## 5. Non-scope
Production WhatsApp onboarding, courier route optimization, refund processing, payment collection, complete TMS replacement and custom model training are excluded. Voice calling is a stretch feature only if the core workflows are reliable.
## 6. Success metrics
Metric	Pilot target
RTO rate	Reduce from 31% to below 24% within four weeks
Re-attempt success	Above 70%
Median resolution time	Under two hours
Initial customer contact	Within 30 minutes of NDR
Cost per verified rescue	Aim for ₹10 or less
Duplicate TMS actions	Zero
Unauthorized commercial promises	Zero
A shipment is considered rescued only after a subsequent successful delivery, rather than merely scheduling another attempt. Pilot performance will be compared against the existing manual workflow.
## 7. Risks and mitigations
Risk	Mitigation
TMS outages and lost responses	Backoff, bounded retries, persistent idempotency keys and reconciliation
Dropped NDR webhooks	Polling and event deduplication
Incorrect AI interpretation	Structured outputs, deterministic validation and customer confirmation
Invalid delivery dates or addresses	IST date restrictions and pincode serviceability checks
PII leakage	Local redaction and protected storage
Opt-out violations	Persistent suppression across messaging workflows
Unsupported or complex requests	Human escalation
## 8. Assumptions and open questions
The TMS remains the source of truth for shipment status and delivery outcomes. The web chat substitutes for production WhatsApp during the pilot. Reminder intervals, metric denominators and the active sandbox URL require confirmation. Live API response schemas and idempotency replay behaviour will be verified during integration.