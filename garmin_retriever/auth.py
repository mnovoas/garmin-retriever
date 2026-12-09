"""Authentication for the Garmin Connect Personal API.

Flow (confirmed live, see docs/api-reference.md):
  1. POST the API key to the token endpoint with `Authorization: ApiKey <key>`.
  2. The response body is a raw JWT (text/plain) -- that IS the bearer token.
  3. The JWT's `exp` claim gives its lifetime (~24h). No refresh token; re-mint on expiry.

Secrets (the API key and the JWT) are never logged.
"""

import base64
import json
import os
from pathlib import Path

import requests

TOKEN_URL = (
    "https://personal.connectapi.garmin.com"
    "/personalapitoken-service/personal-api/personal-api-key/token"
)
KEY_FILES = [
    Path("connect-personal-api-key"),
    Path.home() / ".config" / "garmin" / "connect-personal-api-key",
]
TIMEOUT = 30  # seconds


def load_dotenv(path=".env"):
    """Load KEY=VALUE pairs from a local .env file into os.environ.

    Zero-dependency and intentionally small. Keys defined in the file OVERRIDE
    any value already in the environment: a project-local .env is an explicit,
    gitignored choice, so it should win over a stale value inherited from the
    shell profile (otherwise `.env` would be silently shadowed). Returns the
    list of key names that were set, or [] if the file is absent.

    Supported syntax: blank lines and `#` comments are ignored; an optional
    `export ` prefix is allowed; values may be wrapped in matching single or
    double quotes (quotes are stripped). The secret values are never logged.
    """
    p = Path(path)
    if not p.is_file():
        return []
    loaded = []
    for raw in p.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        key, _, value = line.partition("=")
        key = key.strip()
        if not key:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ[key] = value
        loaded.append(key)
    return loaded


def load_api_key():
    """Resolve the API key: env var first, then the known key files."""
    env_key = os.environ.get("GARMIN_PERSONAL_API_KEY")
    if env_key and env_key.strip():
        return env_key.strip()
    for path in KEY_FILES:
        if path.is_file():
            key = path.read_text().strip()
            if key:
                return key
    checked = ["GARMIN_PERSONAL_API_KEY env var"] + [str(p) for p in KEY_FILES]
    raise RuntimeError("No Garmin API key found. Checked: " + ", ".join(checked))


def _jwt_exp(token):
    """Return the `exp` (unix seconds) from a JWT payload, or None if unreadable."""
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)  # pad to a multiple of 4
        claims = json.loads(base64.urlsafe_b64decode(payload))
        return int(claims["exp"])
    except Exception:
        return None


def mint_token(api_key=None, session=None):
    """Exchange the API key for a bearer JWT.

    Returns (token, exp) where exp is unix seconds or None.
    """
    api_key = api_key or load_api_key()
    http = session or requests
    resp = http.post(
        TOKEN_URL,
        headers={"Authorization": f"ApiKey {api_key}"},
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    token = resp.text.strip()
    if not token:
        raise RuntimeError("Token endpoint returned an empty body.")
    return token, _jwt_exp(token)
