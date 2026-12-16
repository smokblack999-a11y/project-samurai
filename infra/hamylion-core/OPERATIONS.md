# SAMURAI / HAMYLION — Final Operations Block

This package provides a guarded local deployment path. It does not claim production certification.

## 1. Requirements

- Docker Engine and Docker Compose plugin.
- Python 3.10+ for preflight and smoke checks.
- Linux/macOS shell for the optional PostgreSQL backup script.

## 2. First-time configuration

From the repository root:

```bash
cd infra/hamylion-core
cp .env.example .env
```

Replace all three placeholder secrets in `.env` with distinct random values of at least 32 characters. Then restrict file access with `chmod 600 .env`:
- `HAMYLION_API_KEY`
- `WS_TOKEN_SECRET`
- `POSTGRES_PASSWORD`

Do not commit `.env`. Keep a protected backup of the secrets separately. The preflight checker refuses known placeholders and weak/duplicate values without printing them.

## 3. Preflight and deployment

```bash
python scripts/preflight.py
docker compose --env-file .env config --quiet
docker compose --env-file .env up -d --build
docker compose --env-file .env ps
```

The API and Bridge host ports are bound to loopback only:
- HAMYLION API: `127.0.0.1:8000`
- SAMURAI Bridge: `127.0.0.1:8010`

X10THINK, PostgreSQL, and Redis have no published host ports. Put a separately configured authenticated reverse proxy in front of the API before any remote exposure. Do not expose the Bridge directly.

The API applies Alembic migrations at startup. Back up PostgreSQL before upgrades.

## 4. Smoke verification

```bash
HAMYLION_API_KEY='your-key' python scripts/smoke.py
```

The smoke test creates one uniquely keyed test event, verifies idempotent replay, reads its status, requests a short-lived WebSocket token, and checks metrics. It does not delete data. The event remains in the database as an auditable test record.

For the Bridge/X10THINK diagnostic path, send an authenticated event:

```bash
curl -fsS http://127.0.0.1:8010/v1/events/diagnose \
  -H 'Content-Type: application/json' \
  -d '{"type":"samurai.smoke","payload":{"probe":"manual"},"idempotency_key":"replace-with-unique-value","source":"operator"}'
```

The Bridge uses its configured HAMYLION API key. The diagnostic event is persisted through HAMYLION. Deterministic X10THINK findings and recommendations work without an OpenAI key. Paid model analysis remains opt-in and is not configured by default. To enable it, explicitly set `OPENAI_API_KEY` in `.env` and rebuild/recreate X10THINK; this may incur OpenAI API charges. Leave it blank for zero model API usage.

## 5. Delivery ACK contract

Every WebSocket delivery now includes a `delivery_attempt_id`. Consumers must echo it with the event ID:

```json
{"type":"ack","event_id":"evt_...","delivery_attempt_id":"..."}
```

The server accepts an ACK only when the event belongs to the authenticated project, is currently `delivering`, and the attempt ID matches the active attempt. Delayed ACKs from previous attempts are ignored. The REST ACK endpoint likewise requires the `delivery_attempt_id` query parameter.

X10THINK's `/scan`, `/action`, and `/analyze` endpoints require the internal `X-X10THINK-Token` header. Compose provisions this internal token from `HAMYLION_API_KEY`; do not expose X10THINK outside the private Compose network.

## 5. Backup

```bash
bash scripts/backup-postgres.sh ./backups/hamylion-$(date +%Y%m%d-%H%M%S).sql
```

Protect and encrypt backup files. Test restores in a separate environment before relying on them. Never run a restore over the live volume without a separately reviewed recovery procedure.

## 6. Operational checks

```bash
docker compose --env-file .env ps
docker compose --env-file .env logs --tail=200 api worker samurai-bridge x10think
docker compose --env-file .env exec -T postgres pg_isready -U hamylion -d hamylion
docker compose --env-file .env exec -T redis redis-cli ping
```

Dead-letter events can be inspected at `GET /v1/dlq`; replay is an explicit operator action. Retry limits and ACK timeout are configurable in `.env`.

## 7. Autonomy and safety boundary

X10THINK now produces a deterministic, measurement-backed plan without a paid model. It classifies known disk/load findings and emits manual-only recommendations. Execution is disabled, unknown findings do not trigger actions, and no arbitrary shell execution is exposed. A human must approve operational changes.

## 8. Known release blockers

- Docker image build and full Compose startup must be verified on the target host.
- PostgreSQL/Redis crash recovery, duplicate delivery, and real multi-client WebSocket ACK tests remain required.
- Reverse proxy, TLS, external API-key provisioning/rotation, monitoring retention, and restore drills are operator deployment tasks.
- Samsung A54 / Termux has not been device-tested.
- This package is not a production SLA or exactly-once guarantee.
