# MTProto Telegram VPN Bot

[Русская версия](README.ru.md)

Telegram bot for issuing and managing VPN configurations through 3X-UI.

The project uses [aiogram 3](https://docs.aiogram.dev/) and SQLite. It supports:

- user registration and language selection;
- VLESS, VMESS, Trojan, SS, and MTProto configurations;
- QR codes and live subscription links;
- subscription extension and reissue workflows;
- `user`, `moderator`, and `admin` roles;
- Telegram Stars donations;
- support messages;
- user and server statistics;
- traffic-limit and expiry checks;
- automatic deletion of expired or exhausted clients;
- Russian, English, and Bashkir interfaces.

---

## Quick Start

### Requirements

- Docker Engine and Docker Compose;
- a Telegram Bot Token;
- a running 3X-UI instance;
- a Bearer API Token with admin scope;
- access from Docker to 3X-UI through `127.0.0.1`.

### Installation

```bash
cp .env.example .env
```

Set the required values:

```ini
BOT_TOKEN=123456789:telegram_bot_token
BOT_ADMIN_ID=123456789
BOT_MODERATOR_IDS=987654321,987654322

XUI_ACCESS_URL=https://159.194.232.78:8443/Ek9sfa3MIhKDV5hx9K/
XUI_API_TOKEN=replace_with_xui_api_token
```

Start in production mode:

```bash
make up
```

Follow bot logs:

```bash
make logs
```

Recreate the bot after changing `.env`:

```bash
make restart-bot
```

Update the repository and recreate the container:

```bash
make update
```

---

## `/start` and Interactive Menu

`/start` is not limited to sending a welcome message. The bot now uses the user's
stored role and language to build an interactive keyboard:

- regular users receive the main user menu;
- moderators receive moderator commands and reports;
- the primary administrator receives admin commands plus role-switch controls;
- a new user is registered in SQLite and receives language-selection options;
- an existing user gets the `welcome_back` message and the role-specific menu.
  After sending the welcome message, `/start` exits explicitly, so an existing user is not offered language selection again.

The `My VPN` button performs a live profile refresh. It checks the 3X-UI client,
compares the current subscription payload with `vpn_registrations.qr_payload`,
reuses an unchanged QR file, and only regenerates and caches a new QR in a
worker thread when the live payload has changed.
If the 3X-UI links API returns no valid subscription link during initial
issuance, `XUIService._build_uri(...)` builds the fallback link from the inbound
configuration. This method is implemented in `bot/services/xui.py`.

---

## Extension and Reissue Requests

Users can request:

- an extension of the active VPN registration;
- a QR/re-registration reissue when the existing flow requires a new client.

Extension requests have two time protections:

- an approved or pending request cannot be recreated more than once per hour;
- after a decline, the next request is blocked for 24 hours.

The decline cooldown and anti-spam interval are calculated by
`VPNExtensionService`. Request states are stored in SQLite:

- `pending`;
- `processing`;
- `approved`;
- `declined`.

When an administrator approves an extension, the request is atomically claimed
with `pending -> processing` before the 3X-UI API call. A second admin receives
`ExtensionRequestConflict`, so parallel clicks cannot extend the key twice.

Pending extension and reissue requests are available to privileged users
through the admin/menu report and inline request buttons.

## Environment Variables

### Telegram

| Variable | Required | Purpose |
|---|---:|---|
| `BOT_TOKEN` | Yes | Telegram Bot API token |
| `BOT_ADMIN_ID` | No | Telegram ID of the primary administrator |
| `BOT_MODERATOR_IDS` | No | Moderator IDs separated by commas, semicolons, or spaces |

### Application and Database

| Variable | Default | Purpose |
|---|---:|---|
| `APP_ENV` | `production` | Application mode |
| `APP_DEBUG` | `false` | Debug mode |
| `DB_PATH` | `storage/db/bot.sqlite3` | SQLite database path |
| `VPN_DURATION_DAYS` | `7` | Initial VPN registration period |
| `CLIENT_LIMIT_INTERVAL_SECONDS` | `300` | Limit-worker interval; minimum `30` seconds |

### Telegram Operational Logs

Telegram log forwarding is disabled by default.

| Variable | Default | Purpose |
|---|---:|---|
| `TELEGRAM_LOG_ENABLED` | `false` | Enables forwarding of application logs |
| `TELEGRAM_LOG_ADMIN_ID` | `BOT_ADMIN_ID` | Optional separate recipient; falls back to the bot admin |
| `TELEGRAM_LOG_LEVEL` | `ERROR` | Minimum level: `WARNING`, `ERROR`, or `CRITICAL` |
| `TELEGRAM_LOG_QUEUE_MAX` | `50` | Maximum unsent log entries kept in memory |
| `TELEGRAM_LOG_DEDUPE_SECONDS` | `300` | TTL for suppressing identical log entries |
| `TELEGRAM_LOG_MAX_LENGTH` | `3900` | Maximum length of one Telegram log message |
| `TELEGRAM_LOG_SEND_INTERVAL_SECONDS` | `1` | Delay between forwarded log messages |

Example:

```ini
TELEGRAM_LOG_ENABLED=true
TELEGRAM_LOG_ADMIN_ID=
TELEGRAM_LOG_LEVEL=ERROR
TELEGRAM_LOG_QUEUE_MAX=50
TELEGRAM_LOG_DEDUPE_SECONDS=300
TELEGRAM_LOG_MAX_LENGTH=3900
TELEGRAM_LOG_SEND_INTERVAL_SECONDS=1
```

Forwarded logs use an asynchronous queue and do not block the bot event loop.
Identical entries are deduplicated, queue overflow is dropped safely, and
common bot/API credentials are redacted before sending.
On startup failure, the handler flushes queued log entries for up to 3 seconds
before the process exits.

`XUI_WORKER_INTERVAL` is not a supported setting in the current implementation.
Use `CLIENT_LIMIT_INTERVAL_SECONDS`.

```ini
CLIENT_LIMIT_INTERVAL_SECONDS=300
```

### Telegram Stars

| Variable | Default |
|---|---:|
| `DONATION_1` | `10` |
| `DONATION_2` | `100` |
| `DONATION_3` | `500` |
| `DONATION_4` | `1000` |

### VPN Extension

| Variable | Default |
|---|---:|
| `XUI_EXPAND_1` | `1` |
| `XUI_EXPAND_2` | `24` |
| `XUI_EXPAND_3` | `168` |
| `XUI_EXPAND_4` | `720` |

Values are hours.

Configure donation and extension options as separate variables:

```ini
DONATION_1=10
DONATION_2=100
DONATION_3=500
DONATION_4=1000

XUI_EXPAND_1=1
XUI_EXPAND_2=24
XUI_EXPAND_3=168
XUI_EXPAND_4=720
```

The settings module converts `XUI_EXPAND_*` into an `allowed_hours` tuple and
`DONATION_*` into a deduplicated `donation_amounts` tuple.

### 3X-UI

| Variable | Purpose |
|---|---|
| `XUI_ACCESS_URL` | Complete panel URL, including the Web Base Path |
| `XUI_API_TOKEN` | 3X-UI Bearer API Token |
| `XUI_USERNAME` | Login used for fallback authentication |
| `XUI_PASSWORD` | Password used for fallback authentication |
| `XUI_INBOUND_ID` | Optional numeric inbound ID |
| `XUI_FREE_GROUP` | Client group for free users |
| `XUI_PAID_GROUP` | Reserved paid-user group |
| `XUI_VIP_GROUP` | Reserved VIP-user group |
| `XUI_VERIFY_SSL` | Verify the panel TLS certificate |
| `XUI_LIMIT_HWID` | Maximum simultaneous HWID/IPs for new clients |
| `XUI_CLIENTS_CACHE_TTL_SECONDS` | Client-list cache TTL in seconds; default `20`, `0` disables cache |

Example:

```ini
XUI_ACCESS_URL=https://panel.example.com:8443/your-panel-path/
```

The bot converts this URL into a local API address:

```text
https://127.0.0.1:<port>/<base-path>/
```

It sends the original hostname in the HTTP `Host` header.

---

## Project Structure

```text
.
├── bot/
│   ├── admin/          # Administrator access and command logic
│   ├── config/         # Pydantic settings and environment validation
│   ├── db/             # SQLite schema, migrations, and connections
│   ├── handlers/       # Thin Telegram callback and message controllers
│   ├── i18n/           # Russian, English, and Bashkir translations
│   ├── keyboards/      # Reply and inline keyboards
│   ├── moderator/      # Moderator command logic
│   ├── pipeline/       # Reserved for future processing pipelines
│   ├── repositories/   # SQLite entity operations
│   ├── services/       # Use cases and 3X-UI integration
│   ├── user/           # User commands and registration helpers
│   ├── utils/          # Shared time and Telegram utilities
│   ├── workers/        # Background limit checker
│   ├── main.py         # Application lifecycle and polling
│   └── setup.py        # Dependency composition root
├── storage/
│   └── db/             # SQLite database and application state
├── tests/              # Unit tests
├── .env.example
├── docker-compose.yml
├── docker-compose.dev.yml
├── Dockerfile
├── Makefile
├── requirements.txt
├── README.md
└── README.ru.md
```

---

## Application Entry Points

### `bot/main.py`

At startup, `main.py`:

1. creates the Bot and Dispatcher;
2. verifies 3X-UI connectivity and authentication;
3. starts Telegram long polling;
4. starts the client-limit worker;
5. retains strong references to background tasks.

The polling loop retries on Telegram network errors.

### `bot/setup.py`

`setup.py` is the dependency composition root. It creates and registers:

- `Database`;
- `UserRepository`;
- `XUIService`;
- `VPNExtensionService`;
- `ReportService`;
- all Telegram routers.

Services are exposed through `Dispatcher.workflow_data` and injected into handlers.

---

## Module Responsibilities

### Configuration

`bot/config/settings.py` loads and validates `.env` values using Pydantic.

It validates required credentials, integer durations, donation amounts, expansion values, moderator IDs, 3X-UI URL format, and limit-worker interval.

### Database

`bot/db/db.py` owns SQLite schema initialization and connections.

It creates and migrates tables, adds indexes, configures:

- WAL journal mode;
- 30-second busy timeout;
- foreign keys;
- normal synchronous mode.

`UserRepository` owns entity reads and writes. `Database` should not contain application-specific `save_*` methods.

### Repository

`bot/repositories/user_repository.py` is the main persistence API.

It handles:

- users and active roles;
- visits;
- VPN registrations;
- QR payload and image paths;
- support messages;
- donations;
- extension requests;
- reissue requests;
- limit events;
- statistics;
- atomic request claims;
- request status transitions.

#### Atomic Extension Approval

The request is changed atomically:

```sql
UPDATE vpn_extension_requests
SET status = 'processing'
WHERE id = ? AND status = 'pending'
```

Only the first administrator wins the race. On failure, the status is released back to `pending`.

### Handlers

`bot/handlers/callbacks.py` is a router aggregator.

- `user_callbacks.py` handles language, recreation, extension, reissue, and donation callbacks.
- `admin_callbacks.py` handles approval and decline callbacks.
- `messages.py` handles text buttons, support FSM, and fallback text input.

Handlers should only validate Telegram input, call services, and send a response.

### Services

#### `XUIService`

`bot/services/xui.py` integrates with 3X-UI.

It:

- verifies connectivity;
- authenticates by Bearer Token or login fallback;
- discovers inbounds;
- creates and deletes clients;
- updates expiry;
- obtains subscription links;
- generates QR files;
- lists clients and traffic usage;
- closes HTTP sessions and connectors.

Every network operation uses an aiohttp timeout. QR file writes run through `asyncio.to_thread`.
`XUIService` reuses a lazy-initialized shared `aiohttp.ClientSession` with a TCP
connection pool (`Keep-Alive`, pool limit `100`) for lower TLS and TCP overhead.
The session is closed explicitly through `close()`.

#### `VPNExtensionService`

`bot/services/vpn_extension_service.py` contains VPN subscription use cases:

- extension submission;
- decline cooldown;
- one-hour anti-spam protection;
- live expiry calculation;
- panel verification;
- SQLite synchronization;
- atomic approval;
- QR and live-subscription refresh;
- `VPNUserStatus`, `VPNExtensionSubmission`, and `VPNExtensionApproval` results.

#### `ReportService`

`bot/services/report_service.py` builds:

- pending request reports;
- user statistics;
- donation reports;
- expiring-QR reports.

It formats report text and returns it to the Telegram handler.

### Localization

`bot/i18n/` contains:

- `ru.py`;
- `en.py`;
- `ba.py`;
- `__init__.py`.

The bot loads `MESSAGES` by `LANGUAGE_CODE` and exposes `text(language, key, **values)`.

### Keyboards

`bot/keyboards/main.py` contains inline and reply keyboards:

- main menus;
- language selection;
- user/moderator/admin menus;
- role switching;
- VPN extension;
- VPN reissue;
- donations;
- pending-request navigation.

### Workers

`bot/workers/client_limits.py` runs every `CLIENT_LIMIT_INTERVAL_SECONDS`.

It:

1. lists active database registrations;
2. fetches usage from 3X-UI;
3. matches clients by UUID;
4. checks expiry and traffic;
5. deletes the real panel client;
6. stores a limit event;
7. marks the local registration deleted.

Matching is by `client.id == vpn_registrations.xui_client_id`. The real `client.email` is used for deletion.

### Utils

- `time_utils.py`: UTC parsing and localized remaining-time formatting;
- `telegram_retry.py`: retry wrapper for Telegram network failures;
- `logger.py`: reserved shared logging configuration.

---

## Main Workflows

### User Registration

1. `/start` creates or loads a user.
2. `ensure_user_exists` decides the default language from Telegram:
   - Russian;
   - Bashkir;
   - English fallback.
3. The selected language is stored in SQLite.
4. The appropriate keyboard is sent.

### VPN Issuance

1. The user opens `/register` or presses `My VPN`.
2. `XUIService.create_registration` creates a panel client.
3. A unique QR image is saved on disk.
4. The UUID, payload, path, issue date, and expiry are stored in SQLite.
5. The bot sends the image using `FSInputFile`.

### QR Refresh

1. The service retrieves the live subscription link.
2. It compares the live payload with `vpn_registrations.qr_payload`.
3. If the payload is unchanged, the existing image is reused.
4. If it changed, Pillow regenerates the image in a worker thread.
5. The new payload and image path are synchronized to SQLite.

### Extension Approval

1. A pending request is created.
2. Administrators receive extension buttons.
3. The service atomically claims the request.
4. It reads the live expiry.
5. It sends the extension update to 3X-UI.
6. It verifies the resulting expiry.
7. It updates SQLite and the request status.
8. API or database failures return the request to `pending` when possible.

### Reissue Approval

1. The old client is loaded.
2. The real email and remaining expiry are obtained.
3. The old client is deleted.
4. The old registration is marked deleted.
5. A new client is issued.
6. The new registration and QR are saved.
7. The reissue request becomes `approved`.

---

## SQLite Schema

Main tables:

| Table | Purpose |
|---|---|
| `users` | Telegram users and active roles |
| `user_visits` | `/start` and active-user activity |
| `vpn_registrations` | Current and historical VPN registrations |
| `vpn_limit_events` | Traffic-limit and expiry deletion events |
| `support_messages` | Support requests |
| `vpn_extension_requests` | Extension requests |
| `vpn_reissue_requests` | Reissue requests |
| `donations` | Telegram Stars payments |

Indexes include Telegram IDs for registrations and support messages, plus both request tables.

The database is mounted through Docker:

```yaml
volumes:
  - ./storage:/app/storage
```

Default path:

```text
storage/db/bot.sqlite3
```

---

## Access Roles

### User

- `/start`;
- `/help`;
- create and view VPN;
- request extension;
- request reissue;
- send support messages;
- donate via Telegram Stars.

### Moderator

- view moderator statistics;
- handle supported admin reports;
- view pending requests;
- use moderator-specific controls.

Moderators are configured in `BOT_MODERATOR_IDS`.

Moderator access includes supported statistics and reports, but role-sensitive
operations should be guarded by the shared access helpers in
`bot/admin/access.py` rather than hardcoding only `BOT_ADMIN_ID`.

### Administrator

- all moderator capabilities;
- approve or decline extension requests;
- reissue QR codes;
- switch roles;
- run system and user administration commands.

The primary administrator is configured in `BOT_ADMIN_ID`.

---

## Docker

### Production

```bash
docker compose up -d --build
```

The production compose file explicitly sets `network_mode: host`, so the container
shares the host network stack and can reach 3X-UI on `127.0.0.1`. With Bridge
networking, `127.0.0.1` would refer to the container itself.

### Development

```bash
docker compose -f docker-compose.dev.yml up --build
```

The development configuration mounts the repository into `/app`.

---

## Make Commands

| Command | Purpose |
|---|---|
| `make up` | Build and start the container |
| `make down` | Stop the Compose stack |
| `make restart` | Restart Compose infrastructure |
| `make status` | Show container status |
| `make logs` | Follow bot logs |
| `make clean` | Prune Docker build/image cache |
| `make db-reset` | Delete SQLite data and rebuild without cache |
| `make full-reset` | Pull changes, delete database, and rebuild |
| `make update` | Pull changes and recreate containers, preserving data |
| `make restart-bot` | Recreate only the bot container |

`make db-reset` and `make full-reset` permanently delete the SQLite database.

---

## Testing

Run all unit tests:

```bash
python -m unittest discover -s tests -v
```

Compile source files:

```bash
python -m compileall -q bot tests
```

`XUI_EXPAND_*` values are validated by Pydantic before bot startup. Non-numeric
values and values below `1` stop startup with a `Configuration error`;
extension requests also reject allowed-hour values outside the configured allowlist.

Tests cover:

- client UUID matching;
- report formatting;
- extension approval;
- invalid extension duration;
- duplicate approval protection;
- live VPN status;
- QR cache behavior.

---

## Security and Reliability

- Keep `.env` out of Git.
- Never log bot or API tokens.
- Escape Telegram HTML text.
- Validate callback roles.
- Validate Telegram donation charge IDs.
- Limit support messages to 4000 characters.
- Use SQLite foreign keys.
- Use `FSInputFile` for prepared QR files.
- Use `asyncio.to_thread` for Pillow/QR generation.
- Use aiohttp timeouts and connector ownership.
- Retain background tasks with strong references.
- Claim extension requests atomically before external API calls.

---

## Troubleshooting

### 3X-UI Is Unreachable

Check:

- `XUI_ACCESS_URL`;
- Web Base Path;
- port listening on `127.0.0.1`;
- Bearer API Token;
- `XUI_VERIFY_SSL`.

### `database is locked`

The database should report:

```text
journal_mode = wal
busy_timeout = 30000
```

For a live SQLite database:

```sql
PRAGMA journal_mode;
PRAGMA busy_timeout;
```

### Limit Worker Does Not Remove A Client

The client must match:

```text
3X-UI client.id == vpn_registrations.xui_client_id
```

The panel email, not the UUID, must be passed to `delete_client`.

### QR Image Is Stale

The bot requests a live subscription link.

- unchanged payload: reuse the existing image;
- changed payload: regenerate in a worker thread;
- update `qr_payload` in SQLite.

### A Request Is Approved Twice

The first approval atomically changes `pending` to `processing`.

The second approval receives `ExtensionRequestConflict`.
