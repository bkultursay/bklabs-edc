import os
import secrets
import sys
import time
from fastapi import Request, Depends
from sqlalchemy.orm import Session
from passlib.context import CryptContext
from itsdangerous import URLSafeSerializer, BadSignature
from database import get_db
import models

pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")

SESSION_IDLE_SECONDS = 30 * 60          # 30 dakika hareketsizlik
SESSION_ABSOLUTE_SECONDS = 12 * 60 * 60  # 12 saat mutlak oturum süresi


def _load_env_file():
    base = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
    path = os.path.join(base, ".env")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file()

SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
serializer = URLSafeSerializer(SECRET_KEY, salt="session-cookie")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_session_token(user_id: int, login_at: float = None) -> str:
    now = time.time()
    return serializer.dumps({
        "user_id": user_id,
        "login_at": login_at if login_at is not None else now,
        "last_active": now,
    })


def decode_session_token(token: str):
    """Geçerliyse payload sözlüğünü döner, süresi dolmuş veya bozuksa None döner."""
    try:
        data = serializer.loads(token)
        now = time.time()
        login_at = float(data.get("login_at", 0))
        last_active = float(data.get("last_active", 0))
        if now - login_at > SESSION_ABSOLUTE_SECONDS:
            return None
        if now - last_active > SESSION_IDLE_SECONDS:
            return None
        return data
    except (BadSignature, ValueError, TypeError):
        return None


def get_current_user(request: Request, db: Session = Depends(get_db)):
    token = request.cookies.get("session_token")
    if not token:
        return None
    data = decode_session_token(token)
    if not data:
        return None
    user_id = data.get("user_id")
    return db.query(models.User).filter(models.User.id == user_id).first()


def ensure_admin_exists(db: Session):
    admin_user = db.query(models.User).filter(models.User.username == "admin").first()
    if not admin_user:
        admin_password = os.environ.get("ADMIN_PASSWORD")
        if not admin_password:
            raise RuntimeError(
                "ADMIN_PASSWORD tanımlı değil. Lokalde proje klasörüne .env dosyası "
                "(ADMIN_PASSWORD=...), Render'da Environment sekmesine değişken ekleyin."
            )
        new_admin = models.User(
            username="admin",
            email="admin@klinikedc.local",
            password_hash=hash_password(admin_password),
            full_name="Proje Koordinatörü",
            role="admin"
        )
        db.add(new_admin)
        db.commit()
        