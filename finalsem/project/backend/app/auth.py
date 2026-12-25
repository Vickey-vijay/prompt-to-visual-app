"""Password hashing (bcrypt) and signed login tokens (JWT)."""
import re
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8")[:72], bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8")[:72], hashed.encode("ascii"))
    except ValueError:
        return False


def make_token(user_id: int, secret: str, hours: int) -> str:
    expires = datetime.now(timezone.utc) + timedelta(hours=hours)
    return jwt.encode({"sub": str(user_id), "exp": expires}, secret, algorithm="HS256")


def read_token(token: str, secret: str) -> int | None:
    """Return the user id inside a valid token, or None if it is bad or expired."""
    try:
        data = jwt.decode(token, secret, algorithms=["HS256"])
        return int(data["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
