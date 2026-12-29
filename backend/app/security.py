import base64
import hashlib
import json
import hmac
import secrets
import time

from app.config import settings

ITERATIONS = 310_000
TOKEN_MAX_AGE = 60 * 60 * 24 * 7


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${base64.urlsafe_b64encode(salt).decode()}${base64.urlsafe_b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt_text, expected_text = stored.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        salt = base64.urlsafe_b64decode(salt_text)
        expected = base64.urlsafe_b64decode(expected_text)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, int(iterations))
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def issue_token(user_id: int) -> str:
    payload = base64.urlsafe_b64encode(json.dumps({"sub": user_id, "exp": int(time.time()) + TOKEN_MAX_AGE}, separators=(",", ":")).encode()).decode().rstrip("=")
    signature = hmac.new(settings.secret_key.encode(), payload.encode(), hashlib.sha256).digest()
    return f"{payload}.{base64.urlsafe_b64encode(signature).decode().rstrip('=')}"


def read_token(token: str) -> int | None:
    try:
        payload, supplied_signature = token.split(".", 1)
        expected_signature = base64.urlsafe_b64encode(hmac.new(settings.secret_key.encode(), payload.encode(), hashlib.sha256).digest()).decode().rstrip("=")
        if not hmac.compare_digest(supplied_signature, expected_signature):
            return None
        decoded = payload + "=" * (-len(payload) % 4)
        claims = json.loads(base64.urlsafe_b64decode(decoded))
        if int(claims["exp"]) < int(time.time()):
            return None
        return int(claims["sub"])
    except (KeyError, ValueError, TypeError, json.JSONDecodeError):
        return None
