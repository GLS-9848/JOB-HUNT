import hashlib
import json
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .config import get_settings
from .models import AuthAttempt

_ph = PasswordHasher()
_DUMMY_HASH = _ph.hash("timing-equaliser")


def hash_password(pw: str) -> str:
    return _ph.hash(pw)


def verify_password(hashed: str | None, pw: str) -> bool:
    """Checks a dummy hash for unknown accounts, so timing does not reveal which emails exist."""
    try:
        _ph.verify(hashed or _DUMMY_HASH, pw)
        return hashed is not None
    except (VerificationError, InvalidHashError):
        return False


def new_token() -> tuple[str, str]:
    """Returns (token for the client, hash to store)."""
    token = secrets.token_urlsafe(32)
    return token, hash_token(token)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _fernet() -> Fernet:
    return Fernet(get_settings().encryption_key.encode())


def encrypt(data: bytes) -> bytes:
    return _fernet().encrypt(data)


def decrypt(data: bytes) -> bytes:
    return _fernet().decrypt(data)


def encrypt_json(value: dict) -> bytes:
    return encrypt(json.dumps(value).encode())


def decrypt_json(value: bytes | None) -> dict:
    return json.loads(decrypt(value)) if value else {}


# --------------------------------------------------------------------------- rate limiting
def too_many(db: Session, key: str, limit: int, minutes: int) -> bool:
    since = datetime.now(UTC) - timedelta(minutes=minutes)
    n = db.scalar(select(func.count()).select_from(AuthAttempt).where(AuthAttempt.key == key, AuthAttempt.at > since))
    return (n or 0) >= limit


def record_attempt(db: Session, key: str) -> None:
    db.add(AuthAttempt(key=key))


def clear_attempts(db: Session, key: str) -> None:
    db.execute(delete(AuthAttempt).where(AuthAttempt.key == key))


# --------------------------------------------------------------------------- encrypted files
def store_file(data: bytes) -> str:
    key = uuid.uuid4().hex
    root = get_settings().storage_dir
    root.mkdir(parents=True, exist_ok=True)
    (root / key).write_bytes(encrypt(data))
    return key


def read_file(key: str) -> bytes:
    return decrypt((get_settings().storage_dir / uuid.UUID(key).hex).read_bytes())


def delete_file(key: str) -> None:
    (get_settings().storage_dir / uuid.UUID(key).hex).unlink(missing_ok=True)
