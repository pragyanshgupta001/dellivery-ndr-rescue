# Database Architecture

The application uses PostgreSQL with asynchronous
SQLAlchemy, asyncpg and Alembic migrations.

## Core entities

- Tenants provide TMS credential-based isolation.
- Shipments are unique within each tenant.
- NDR events represent delivery failures.
- Conversations retain the agent's persistent state.
- Messages preserve conversation history.
- TMS actions store confirmed business operations.
- Timeline events provide an application audit trail.
- Scheduled jobs support reminders and escalation.
- Opt-outs prevent further customer messaging.
- Brand configurations define permitted actions.

## Data integrity

Unique constraints prevent duplicate shipment,
NDR, action and scheduled job records.

NDR ingestion and its timeline event are recorded
in a single database transaction.

The TMS remains authoritative for shipment status.

## Privacy

API keys must not appear in logs or public files.
Tenant identifiers use API-key fingerprints.
Customer references use HMAC-based pseudonyms.
Addresses and message content remain restricted
to authorized backend workflows.

## Migrations

Run from backend/:

    python -m alembic upgrade head