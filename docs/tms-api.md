# Dellivery TMS API Integration

## Authentication

All authenticated requests use the Authorization
header with a Bearer API key.

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| POST | /v1/sandbox/tenants | Create sandbox tenant |
| GET | /v1/ndr | Retrieve paginated NDR events |
| GET | /v1/shipments/{awb} | Retrieve shipment details |
| GET | /v1/pincodes/{pincode} | Check serviceability |
| POST | /v1/shipments/{awb}/reattempt | Schedule re-attempt |
| POST | /v1/shipments/{awb}/address | Update address |
| POST | /v1/shipments/{awb}/payment-mode | Switch to prepaid |
| POST | /v1/shipments/{awb}/rto | Confirm return |
| POST | /v1/shipments/{awb}/opt-out | Record opt-out |
| POST | /v1/webhooks | Register webhook |

## Constraints

- 30 requests per minute per API key.
- NDR feed is paginated.
- Default page size: 50.
- Follow next_page until it is null.
- Retry transient network errors and server failures.
- Respect Retry-After on HTTP 429.
- Write requests support Idempotency-Key.
- Re-attempt dates: today through three days ahead in IST.
- Sundays are not allowed.
- Slots: morning, afternoon, evening.
- Address corrections require serviceability validation.

## Reliability strategy

Use a shared Redis-backed rate limiter and bounded
exponential backoff with jitter.

Persist operation identifiers before business writes
and reuse the same idempotency key and payload for
every retry of the same action.

## Open integration questions

Verify the active sandbox URL, response envelopes,
shipment status values, pincode response structure
and idempotency replay responses with a test tenant.

## Verified live response contracts

### NDR feed

- Records field: data
- Current page: page
- Page size: per_page
- Total matching records: total
- Next page: next_page

### Shipment details

Confirmed fields:

- awb
- brand
- status
- payment_mode
- cod_amount
- address
- next_attempt
- opted_out
- timeline

### Pincode serviceability

- pincode: string
- valid: boolean
- serviceable: boolean

A valid pincode can still be unserviceable.
Both fields must be evaluated before an address update.

### Sandbox verification

Tenant creation, NDR retrieval, shipment retrieval
and pincode lookup were verified through Postman.
Live mutation and idempotency behaviour remain
to be tested using authorized test shipments.