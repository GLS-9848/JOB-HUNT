"""AI and email provider settings: saved by an administrator, encrypted in the database."""
from sqlalchemy.dialects.postgresql import insert

from ..db import system_session
from ..models import AppSetting
from ..security import decrypt_json, encrypt_json


def _get(key: str) -> dict:
    with system_session() as s:
        row = s.get(AppSetting, key)
        return decrypt_json(row.value_encrypted) if row else {}


def save(key: str, value: dict) -> None:
    blob = encrypt_json(value)
    with system_session() as s:
        stmt = insert(AppSetting).values(key=key, value_encrypted=blob)
        s.execute(stmt.on_conflict_do_update(index_elements=["key"], set_={"value_encrypted": blob}))
        s.commit()


def ai() -> dict:
    return _get("ai")


def email() -> dict:
    return _get("email")
