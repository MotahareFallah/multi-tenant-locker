# multi-tenant-locker

Multi-tenant parcel locker management backend. Django, Django REST Framework, PostgreSQL, Celery and Redis.

> Status: v1 is complete: the backend, a customer portal, a staff panel and an
> admin for the platform. What it knowingly does not do is listed in
> [Known gaps](docs/known-gaps.md).

## Goals

The aim is a backend whose guarantees are testable, not a set of CRUD endpoints:

- **Tenant isolation**: one PostgreSQL schema per organization, selected only from a trusted server-side mapping.
- **Guarded state machine**: parcel status changes only through validated transitions.
- **Failure handling**: device operations are recorded separately from parcel status. A failed or unknown device result never marks a parcel as delivered.
- **Concurrency safety**: two simultaneous pickups of the same parcel cannot both succeed.
- **Idempotency**: repeating a request with the same key does not repeat its side effects.

## Scope (v1)

- Tenant provisioning and context management
- Users, memberships and role-based access (Admin, Operator)
- Lockers with sized compartments, and parcels with a validated state machine
- Device simulator with fault injection (timeout, unknown result)
- Idempotency keys and row locking on pickup
- Celery tasks: parcel expiry, recovery of stuck pickups and cleanup
- Isolation, concurrency and failure tests on real PostgreSQL, plus CI
- A small customer portal and a staff panel for parcels, members and lockers in `frontend/`
- The Django admin for the people who run the platform (users, organizations, memberships)

Deliberately out of scope for v1: notifications beyond the pickup SMS, a full
transactional outbox, billing, and a real SMS provider
and device driver.

## Getting started

Requirements: [uv](https://docs.astral.sh/uv/) and Docker.
PostgreSQL is required; SQLite is deliberately not supported (see ADR-0001).

    cp .env.example .env
    # in .env, set DJANGO_SECRET_KEY and OTP_HMAC_KEY to two different random values,
    # for example: python3 -c "import secrets; print(secrets.token_urlsafe(50))"
    docker compose up -d
    uv sync
    uv run python manage.py check --database default

PostgreSQL is published on host port 5433 and Redis on 6379.

The next steps (migrations, the first organization, a first request) are in
[Running locally](#running-locally). The web pages in `frontend/` need no build; see
[frontend/README.md](frontend/README.md).

## Roadmap

- [x] Project skeleton (uv, Django, DRF, SimpleJWT)
- [x] PostgreSQL and Redis via Docker Compose
- [x] Settings loaded from environment
- [x] CI (lint, migration check, tests)
- [x] OTP service (purpose-scoped codes, per-phone limits, deploy checks)
- [x] OTP endpoints with per-IP throttling (Redis-backed)
- [x] Tenancy architecture decision (ADR-0002)
- [x] Tenant provisioning (an Organization and its own schema)
- [x] Tenant context (membership-gated schema activation)
- [x] Users and memberships
- [x] Role-based permissions (Admin and Operator)
- [x] Member management (add, change role, deactivate)
- [x] Lockers and compartments (admin endpoints)
- [x] Parcels and the state machine (ADR-0003)
- [x] Device simulator with fault injection
- [x] Idempotency keys and pickup with row locking
- [x] HTTP API for staff and customers (ADR-0004)
- [x] Celery: expiry, recovery of stuck pickups and cleanup
- [x] Isolation, concurrency and failure test suite
- [x] Customer portal (`frontend/`: sign in, parcels, pickup)
- [x] Staff panel for parcels (`frontend/staff/`: list, create, deposit, send the pickup code)
- [x] Staff panel for members (add, change role, switch on or off)
- [x] Staff panel for lockers (add lockers and compartments, switch them on or off)
- [x] Django admin for the platform (users, organizations, memberships)

## After v1

Not part of v1:

- Sign-in for staff through an identity provider (SSO with OpenID Connect), with its own ADR.
- A real SMS provider and a real device driver (see [Known gaps](docs/known-gaps.md)).
- Lockers and parcels in the Django admin, and a read-only support role (see Known gaps).

## Authentication

Everyone signs in with a mobile phone number and a one-time code. Verifying a
number proves ownership only; it grants no organization permissions. See
[ADR-0001](docs/adr/0001-otp-authentication.md) for the design, the MVP limits
and the throttling decisions.

Endpoints (under `/api/v1/auth/`): `otp/request/`, `otp/verify/` (returns a JWT
pair), `token/refresh/` (rotates the refresh token) and `token/blacklist/`
(logout).

The OTP endpoints are rate limited per client IP (`OTP_REQUEST_IP_RATE`,
`OTP_VERIFY_IP_RATE`). **Set `TRUSTED_PROXY_COUNT` to the number of reverse
proxies in front of the app** (default `0`: only the socket address is used and
`X-Forwarded-For` is ignored). With the wrong value, either every user shares one
limit (too low) or a forged header can dodge it (too high).
`manage.py check --deploy` warns while it is `0`.

Maintenance: Celery beat runs both cleanups daily (see Background jobs). They can
also be run by hand: `manage.py purge_otp_challenges` deletes old closed or
expired OTP challenges, and SimpleJWT's `manage.py flushexpiredtokens` clears
expired entries from the token blacklist.

## Organizations

Each organization has its own PostgreSQL schema ([ADR-0002](docs/adr/0002-tenancy.md)).
Users, memberships and tokens live in the `public` schema; lockers, parcels and
idempotency keys live in the organization's schema. Apply migrations with
`uv run python manage.py migrate_schemas` (shared apps in `public`, then every
organization's schema). A platform operator creates an organization and its first
admin with:

```bash
uv run python manage.py create_organization --name "Acme" --slug acme --admin-phone 09123456789
```

There is no public endpoint for creating organizations yet.
A platform operator can also do this in the Django admin (see
[Platform admin](#platform-admin)).

Tenant endpoints live under `/api/v1/orgs/<slug>/` and are served only to active
members; `GET /api/v1/orgs/<slug>/` returns the organization and the caller's role.
Anyone else gets the same 404 whether the organization exists or not. A member
without the required role gets a 403. `GET /api/v1/orgs/<slug>/members/` lists the
memberships and is for admins only. Admins also add members (`POST` to the same
URL, with a phone number and a role) and change a member's role or active flag
(`PATCH /api/v1/orgs/<slug>/members/<id>/`). Members are never deleted, only
deactivated, and an organization cannot lose its last active admin (409).

How a request reaches an organization's data
([ADR-0002](docs/adr/0002-tenancy.md)):

```mermaid
sequenceDiagram
    participant C as Client
    participant V as Tenant view
    participant P as public schema
    participant T as organization schema
    C->>V: request to /api/v1/orgs/acme/... with a token
    V->>V: authenticate the token
    V->>P: active membership for this user and slug?
    alt no membership
        V-->>C: 404, the same as for an unknown slug
    else member
        V->>T: activate the schema org_xxxxxxxxxxxx
        T-->>V: lockers and parcels of this organization
        V-->>C: response
    end
    Note over V,P: the schema is reset to public when the request ends, also after an error
```

## Platform admin

The Django admin at `/admin/` is for the people who run the platform, not for an
organization's staff (they use the staff panel). It runs in the `public` schema, so
it shows users, organizations, memberships and one-time code challenges. Lockers
and parcels live in each organization's schema and are not in it (see
[docs/known-gaps.md](docs/known-gaps.md)).

A platform operator is a superuser with a password. Create one with a phone number
that is not an account yet, written in international form:

```bash
uv run python manage.py createsuperuser
```

Then sign in at `/admin/` with the phone number and the password. People who sign in
with one-time codes have no usable password and are not staff, so they cannot open
the admin.

- Users: search and read. The staff and superuser flags are read-only, and users
  can be neither added nor deleted.
- Organizations: create one with its first admin (the same service as
  `create_organization`) and rename it. The slug and the schema name cannot be
  changed, and an organization is never deleted.
- Memberships: list and filter, and make admin, make operator, deactivate or
  reactivate. These actions use the same services as the API, so an organization
  still cannot lose its last active admin.
- One-time code challenges: read-only, without the code hash.

In production give the superuser a strong password and keep `/admin/` off the
public internet (a private network or a VPN). Session and CSRF cookies are `Secure`
whenever `DEBUG` is off.

## Lockers, parcels and pickup

A locker has compartments of a size (small, medium or large). A parcel is stored
in a free compartment of its own size, and its status changes only through
`parcels.state_machine.transition()` ([ADR-0003](docs/adr/0003-parcel-lifecycle.md)):

- `CREATED` -> `STORED` (deposit) -> `READY_FOR_PICKUP` (a pickup code was texted)
  -> `PICKUP_IN_PROGRESS` (the right code) -> `DELIVERED`.
- A device fault or timeout during pickup gives `PICKUP_FAILED`, never
  `DELIVERED`. An operator sends a new code to retry; after 3 failed attempts an
  operator override is needed.
- `CREATED`, `STORED`, `READY_FOR_PICKUP` and `PICKUP_FAILED` become `EXPIRED`
  when the storage period (`PARCEL_STORAGE_DAYS`) ends.

The same rules as a diagram. Any other change is refused with a 409:

```mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> STORED: deposit
    STORED --> READY_FOR_PICKUP: pickup code sent
    READY_FOR_PICKUP --> PICKUP_IN_PROGRESS: right code
    PICKUP_IN_PROGRESS --> DELIVERED: door opened
    PICKUP_IN_PROGRESS --> PICKUP_FAILED: device fault or timeout
    PICKUP_FAILED --> READY_FOR_PICKUP: operator sends a new code
    CREATED --> EXPIRED: storage period ends
    STORED --> EXPIRED
    READY_FOR_PICKUP --> EXPIRED
    PICKUP_FAILED --> EXPIRED
    DELIVERED --> [*]
    EXPIRED --> [*]
```

The database enforces the rest: one active parcel per compartment, and an
occupying status needs a compartment.

All paths are under `/api/v1/orgs/<slug>/`
([ADR-0004](docs/adr/0004-http-api.md)):

| Who | Endpoint | What it does |
|---|---|---|
| Admin | `lockers/`, `lockers/<code>/` | list, create, read and switch lockers on or off |
| Admin | `lockers/<code>/compartments/`, `.../compartments/<number>/` | add a compartment, switch it on or off |
| Operator | `POST parcels/` | create a parcel |
| Operator | `GET parcels/`, `GET parcels/<tracking_code>/` | list (filter with `?status=`) and read, with history |
| Operator | `POST parcels/<tracking_code>/deposit/` | put it into a compartment |
| Operator | `POST parcels/<tracking_code>/pickup-code/` | text a new pickup code to the recipient |
| Customer | `GET my/parcels/`, `GET my/parcels/<tracking_code>/` | the customer's own parcels |
| Customer | `POST my/parcels/<tracking_code>/pickup/` | open the door with `{"code": "..."}` |

Admins can do everything operators can. Customers are the recipients of parcels:
they are not members of the organization, they sign in with their phone number
like everyone else, and they can reach only parcels addressed to their own number.
Someone else's parcel looks exactly like one that does not exist (404).

Every state-changing `POST` requires an `Idempotency-Key` header. Repeating a
request with the same key returns the first response again
(`Idempotent-Replayed: true`) and does not run it twice. The pickup code is
texted and never appears in any HTTP response or stored response. A device fault
answers 502 and a device timeout 504; the parcel is then `PICKUP_FAILED`. The
customer pickup endpoint also has a per-IP limit (`PICKUP_IP_RATE`).

## Background jobs

Celery runs the periodic work. Start one worker and exactly one beat process:

```bash
uv run celery -A config worker --loglevel=info
uv run celery -A config beat --loglevel=info
```

The broker is Redis database 1 (`CELERY_BROKER_URL`); the cache uses database 0.

| Task | What it does | How often |
|---|---|---|
| `parcels.expire_overdue` | expires parcels past their storage period | `PARCEL_EXPIRY_INTERVAL_SECONDS` (5 min) |
| `parcels.recover_stuck_pickups` | fails pickups stuck in `PICKUP_IN_PROGRESS` longer than `PICKUP_RECOVERY_MINUTES` | `PICKUP_RECOVERY_INTERVAL_SECONDS` (1 min) |
| `idempotency.purge_expired_keys` | deletes expired idempotency keys | `PURGE_INTERVAL_SECONDS` (daily) |
| `accounts.purge_otp_challenges` | deletes old closed or expired OTP challenges | `PURGE_INTERVAL_SECONDS` (daily) |
| `accounts.flush_expired_tokens` | clears expired refresh tokens | `PURGE_INTERVAL_SECONDS` (daily) |

Tasks that touch organization data visit every organization with an explicit
`tenant_context`: there is no implicit tenant outside a request (ADR-0002). A
failure in one organization is logged and does not stop the others; once all were
tried, the task ends as failed, so the problem shows in Celery and not only in
the log. All tasks are safe to run twice.

## Running locally

A walkthrough of the full flow on a development machine. In development the
SMS backend prints the code to the server log instead of sending it.

Once the containers are up and the migrations are applied (the first two commands
below), `seed_demo` creates an organization with two lockers and three parcels
(created, stored and ready for pickup), with you as its admin and as the recipient:

```bash
uv run python manage.py seed_demo --phone 09123456789
```

It prints the pickup code of the ready parcel once, and the addresses of the staff
panel and the customer portal. It refuses to run when `DEBUG` is off (`--force`
overrides that), and running it again changes nothing.

```bash
docker compose up -d db redis
uv run python manage.py migrate_schemas
uv run python manage.py create_organization --name "Acme" --slug acme --admin-phone 09123456789
uv run python manage.py runserver 8010   # any free port works
```

In another terminal, request a code for the admin phone:

```bash
curl -s -X POST http://127.0.0.1:8010/api/v1/auth/otp/request/ \
  -H "Content-Type: application/json" -d '{"phone_number": "09123456789"}'
```

The server log shows a line like `DEV SMS to +98...: Your verification code is ...`.
Use that code to sign in:

```bash
curl -s -X POST http://127.0.0.1:8010/api/v1/auth/otp/verify/ \
  -H "Content-Type: application/json" \
  -d '{"phone_number": "09123456789", "code": "<code from the log>"}'
```

The response contains `access` and `refresh` tokens. Call the organization
endpoint with the access token:

```bash
curl -s http://127.0.0.1:8010/api/v1/orgs/acme/ \
  -H "Authorization: Bearer <access token>"
```

It returns the organization's slug and name and your role. A user who is not an
active member of `acme` gets the same `404` as for an organization that does
not exist.

## Tests

    docker compose up -d db redis
    uv run pytest

The tests run against real PostgreSQL and Redis, so about 600 of them take a few
minutes: each test that needs an organization builds its own schema. They cover
tenant isolation, concurrent pickups, deposits and idempotency keys (with real
threads and row locks), every device fault, replay of stored responses, the
background tasks and the HTTP API for each role. Celery tasks are tested by calling
their functions directly and by running each task eagerly with `.apply()`, without
a broker or worker.

## CI and deployment

GitHub Actions (`.github/workflows`) runs on every pull request and on pushes to
`main`, with PostgreSQL and Redis as services: `uv sync --locked`, `ruff check`,
`makemigrations --check`, `manage.py check`, `migrate_schemas` and `pytest`.

There is no deployment pipeline and no Dockerfile for the application:
`docker-compose.yml` only starts PostgreSQL and Redis for development. Production
settings are guarded by deploy checks, which `manage.py check --deploy` runs. They
report the console SMS backend, an incomplete HTTP SMS configuration, a missing
or weak `OTP_HMAC_KEY`, `TRUSTED_PROXY_COUNT` left at 0, the device simulator as
`DEVICE_BACKEND` (`parcels.E002`), and an SSL redirect that would loop because
`TRUSTED_PROXY_COUNT` is above 0 but `BEHIND_TLS_PROXY` is not set
(`accounts.W002`). A `DEVICE_BACKEND` that cannot be imported is an error in every
environment (`parcels.E001`).

HTTPS hardening comes from the environment. `SECURE_SSL_REDIRECT`,
`SESSION_COOKIE_SECURE` and `CSRF_COOKIE_SECURE` are on by default when
`DJANGO_DEBUG` is off. `SECURE_HSTS_SECONDS` stays 0 until you choose a value,
because a browser that has seen HSTS insists on HTTPS for that long.
`BEHIND_TLS_PROXY=1` trusts `X-Forwarded-Proto` and is only safe behind a reverse
proxy that terminates TLS and overwrites that header.

## Design decisions

- [ADR-0001](docs/adr/0001-otp-authentication.md): sign-in with a phone number and
  a one-time code.
- [ADR-0002](docs/adr/0002-tenancy.md): one PostgreSQL schema per organization.
- [ADR-0003](docs/adr/0003-parcel-lifecycle.md): the parcel state machine, pickup,
  device failures and idempotency.
- [ADR-0004](docs/adr/0004-http-api.md): the HTTP API for staff and customers.
- [ADR-0005](docs/adr/0005-sso.md): single sign-on for staff through an
  organization's own identity provider (proposed).

## Known gaps

What the project knowingly does not do, and why, is in
[docs/known-gaps.md](docs/known-gaps.md).
