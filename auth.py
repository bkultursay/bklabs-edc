import os
import secrets
import sys
from fastapi import Request, Depends
from sqlalchemy.orm import Session
from passlib.context import CryptContext
from itsdangerous import URLSafeSerializer, BadSignature
from database import get_db
import models

# Şifre hashleme motoru (ekstra C derlemesi gerektirmeyen güvenli standart)
pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")


def _load_env_file():
    """Lokal kullanım için: proje klasöründeki .env dosyasını okur (git'e eklenmez).
    Render'da .env yerine Environment sekmesindeki değişkenler kullanılır."""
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

# Tarayıcı çerezini (cookie) imzalamak için gizli anahtar.
# SECRET_KEY tanımlı değilse rastgele üretilir (her yeniden başlatmada oturumlar kapanır).
SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
serializer = URLSafeSerializer(SECRET_KEY, salt="session-cookie")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_session_token(user_id: int) -> str:
    return serializer.dumps({"user_id": user_id})


def get_current_user(request: Request, db: Session = Depends(get_db)):
    """Tarayıcıdaki çerezden giriş yapmış kullanıcıyı bulur."""
    token = request.cookies.get("session_token")
    if not token:
        return None
    try:
        data = serializer.loads(token)
        user_id = data.get("user_id")
        return db.query(models.User).filter(models.User.id == user_id).first()
    except BadSignature:
        return None


def ensure_admin_exists(db: Session):
    """Sistem ilk açıldığında admin kullanıcısı yoksa otomatik oluşturur."""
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
        