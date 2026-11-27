"""Firebase Admin operations; credentials are supplied by ADC or the emulator."""
from functools import lru_cache
from datetime import timedelta
import os

try:
    import firebase_admin
    from firebase_admin import auth
except ImportError:
    firebase_admin = None
    auth = None

from ..config import settings


@lru_cache(maxsize=1)
def app():
    project = settings().firebase_project_id
    if not project:
        raise RuntimeError("Firebase project is not configured")
    return firebase_admin.initialize_app(options={"projectId": project}, name="medshield")


def verify_id(token: str) -> dict:
    return auth.verify_id_token(token, app=app(), check_revoked=True)


def create_cookie(token: str) -> str:
    return auth.create_session_cookie(token, expires_in=timedelta(minutes=settings().session_minutes), app=app())


def verify_cookie(token: str) -> dict:
    return auth.verify_session_cookie(token, app=app(), check_revoked=True)


def revoke(uid: str) -> None:
    auth.revoke_refresh_tokens(uid, app=app())


def create_member(email: str, password: str, name: str) -> str:
    return auth.create_user(email=email, password=password, display_name=name, app=app()).uid


def identity_key(uid: str) -> str:
    return f"{settings().firebase_project_id}:{uid}"


def ready() -> bool:
    if not settings().firebase_project_id:
        return False
    if os.environ.get("FIREBASE_AUTH_EMULATOR_HOST"):
        return True
    import google.auth
    try:
        google.auth.default()
        return True
    except Exception:
        return False
