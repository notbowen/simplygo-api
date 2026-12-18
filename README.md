# simplygo

Unofficial, zero-dependency Python client library for the Singapore SimplyGo (EZ-Link) backend API, reverse-engineered from the SimplyGo Android app (`9.33.2`).

This project is an **importable Python library only** (not a CLI) built strictly on the Python 3.10+ standard library.

For full endpoint schemas, required headers, and APK traceability, see [`docs/API_PROTOCOL.md`](docs/API_PROTOCOL.md).

---

## Installation

### Editable install (in environments with `pip`)

```bash
pip install -e .
```

### Direct source usage (zero dependencies)

```bash
PYTHONPATH=src python3 -c "import simplygo; print(simplygo.__all__)"
```

Requirements: **Python >= 3.10** (no external runtime dependencies).

---

## Configuration & Credentials

`SimplyGoClient` can be configured programmatically via `SimplyGoConfig`, from environment variables (`SimplyGoClient.from_env()`), from a local JSON or dotenv-style `KEY=VALUE` file (`SimplyGoClient.from_file(...)`), or using layered resolution (`SimplyGoClient.load(...)`).

### Environment Variables

| Variable | Description |
|---|---|
| `SIMPLYGO_MOBILE_OR_EMAIL` | Account mobile number or email (fallback: `SIMPLYGO_USERNAME`) |
| `SIMPLYGO_PASSWORD` | Account password |
| `SIMPLYGO_PIN_CODE` | Optional 2FA / OTP PIN code |
| `SIMPLYGO_ACCESS_TOKEN` | Existing `X-AUTH-TOKEN` |
| `SIMPLYGO_CLIENT_ID` | Existing `X-CLIENT-ID` |
| `SIMPLYGO_REFRESH_TOKEN` | Refresh token for `v1/user/refresh_token` |
| `SIMPLYGO_TOKEN_STORE_PATH` | Path to JSON file used to persist/reload `TokenSession` (`0600`) |
| `SIMPLYGO_CONFIG_FILE` | Path to JSON or `KEY=VALUE` config file |
| `SIMPLYGO_BASE_URL` | Override base URL (default: `https://simplygobff.ezlink.com.sg`) |
| `SIMPLYGO_DEVICE_ID` | Device UUID (default: deterministic UUIDv5 for host/user) |
| `SIMPLYGO_DEVICE_NAME` | Device name sent on login (default: `Google Pixel 7`) |
| `SIMPLYGO_DEVICE_MODEL` | `X-DEVICE-MODEL` header value |
| `SIMPLYGO_OS_VERSION` | `X-OS-VERSION` header value |
| `SIMPLYGO_TIMEOUT` | Request timeout in seconds (positive finite float, default: `30.0`) |

### Local Config File

JSON example (`simplygo_credentials.json`):

```json
{
  "mobile_or_email": "user@example.com",
  "password": "your-password",
  "token_store_path": "~/.config/simplygo/session.json"
}
```

Dotenv-style `KEY=VALUE` example:

```ini
SIMPLYGO_MOBILE_OR_EMAIL=user@example.com
SIMPLYGO_PASSWORD=your-password
SIMPLYGO_TOKEN_STORE_PATH=~/.config/simplygo/session.json
```

### `SimplyGoClient.load()` Precedence

1. **Config file layer**: explicit `config_file` argument, else `SIMPLYGO_CONFIG_FILE`, else `./simplygo_credentials.json` or `~/.config/simplygo/credentials.json` if present.
2. **Token store layer**: if `token_store_path` exists, loads stored `access_token`, `client_id`, and `refresh_token` for any unset token fields.
3. **Environment overrides**: non-empty `SIMPLYGO_*` environment variables override values from files.

When `token_store_path` is configured, `login()`, `refresh_access_token()`, and automatic 401 token refreshes persist the updated `TokenSession` with `0600` file permissions, and `logout()` clears the token file.

---

## Usage Examples

### 1. Public App Status & Authentication

```python
from simplygo import SimplyGoClient, SimplyGoTwoFactorRequiredError

client = SimplyGoClient.load()

# Public endpoint (no auth required)
status = client.get_app_status()
print("Latest version:", status.latest_version, "Force update:", status.force_update)

# Authenticate using configured tokens, refresh token, or credentials
try:
    session = client.ensure_authenticated()
except SimplyGoTwoFactorRequiredError as challenge:
    # Request OTP via SMS or email, then re-login with pin_code
    print("2FA challenge:", challenge.challenge_code)
    # client.send_mobile_otp("91234567")  # or client.send_email_otp("user@example.com")
    otp = input("Enter OTP: ").strip()
    profile = client.login(pin_code=otp)
else:
    profile = client.get_profile()

print(f"Signed in as {profile.first_name} {profile.last_name} ({profile.client_id})")
```

### 2. Cards, Balances & Details

```python
overview = client.get_cards_v2()
for card in overview.all_cards:
    print(card.can, card.card_name, card.resolved_card_type.value, card.balance)

    detail = client.get_card_detail(card.can, card_type=card.resolved_card_type)
    card_status = client.get_card_status(card.can)
    print("  Amount:", detail.amount, "Status:", card_status.status_message)
```

### 3. Card Transactions (V5) & Pagination

```python
from datetime import date, timedelta

end = date.today()
start = end - timedelta(days=30)

for page in client.iter_card_transactions(card, start_date=start, end_date=end, max_pages=5):
    for txn in page.transactions:
        print(txn.display_txn_datetime, txn.merchant_name, txn.display_txn_amount)
```

Type-specific V5 methods are also available:
- `client.get_abt_transactions(can, ...)`
- `client.get_cbt_transactions(can, ...)`
- `client.get_emv_transactions(lta_token, ...)`

### 4. E-Wallets & Notifications

```python
wallets = client.get_ewallets()
for wallet in wallets:
    print(wallet.ewallet_id, wallet.name, wallet.available_balance_in_dollar)
    txns = client.get_ewallet_transactions(wallet.ewallet_id, page_no=1, page_size=20)
    print("  Transactions fetched:", len(txns.transactions))

unread = client.get_unread_notification_count()
notifications = client.get_latest_notifications()
print("Unread notifications:", unread, "Latest count:", len(notifications))
```

### 5. Logout

```python
client.logout()
```

---

## Running Tests

### Offline Mocked Unit Tests

Runs entirely offline using `unittest.mock` and simulated BFF responses (live tests skip automatically when no credentials/tokens are configured):

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

### Live Verification Test

Set either valid tokens or login credentials via environment variables (or a config file via `SIMPLYGO_CONFIG_FILE`):

```bash
SIMPLYGO_ACCESS_TOKEN="..." SIMPLYGO_CLIENT_ID="..." SIMPLYGO_REFRESH_TOKEN="..." \
  PYTHONPATH=src python3 -m unittest tests/test_live_api.py -v
```
