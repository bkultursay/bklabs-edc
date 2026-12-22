import os
import secrets
import sys
import re
import threading
import time
from typing import Optional
from fastapi import Request, Depends
from sqlalchemy.orm import Session
from passlib.context import CryptContext
from itsdangerous import URLSafeSerializer, BadSignature
from database import get_db
import models

pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")

SESSION_IDLE_SECONDS = 30 * 60          # 30 dakika hareketsizlik
SESSION_ABSOLUTE_SECONDS = 12 * 60 * 60  # 12 saat mutlak oturum süresi

MIN_PASSWORD_LENGTH = 10
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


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

SECRET_KEY = os.environ.get("SECRET_KEY", "").strip()
if not SECRET_KEY:
    # Rastgele anahtarla sessizce açılmak her yeniden başlatmada herkesi çıkışa zorlar ve bir yapılandırma
    # hatasını gizler; bu yüzden anahtar yoksa uygulama başlamaz.
    raise RuntimeError(
        "SECRET_KEY tanımlı değil. Oturum çerezlerini imzalamak için uzun, rastgele bir değer gerekir. "
        "Lokalde: export SECRET_KEY=... (veya proje klasöründeki .env dosyasına SECRET_KEY=... satırı); "
        "Render'da: Environment sekmesine SECRET_KEY değişkeni ekleyin. "
        "Örnek değer üretmek için: python -c \"import secrets; print(secrets.token_hex(32))\""
    )
if len(SECRET_KEY) < 16:
    # Çalışan bir kurulumu bozmamak için başlatmayı engellemiyoruz; yalnızca uyarıyoruz.
    print("UYARI: SECRET_KEY çok kısa (<16 karakter). Uzun ve rastgele bir değer kullanın.", file=sys.stderr)
serializer = URLSafeSerializer(SECRET_KEY, salt="session-cookie")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


# Kullanıcı bulunamasa bile şifre doğrulaması yapılır; böylece yanıt süresi kullanıcı
# adının var olup olmadığını belli etmez.
DUMMY_HASH = pwd_context.hash("bklabs-dummy-password")


class LoginLimiter:
    """Bellek içi giriş denemesi sınırlayıcı (tek süreçli dağıtım için).

    - Aynı kullanıcı adı için pencere içinde en fazla `user_max` başarısız deneme
    - Aynı istemci adresi için pencere içinde en fazla `ip_max` başarısız deneme
    Sınır aşılınca pencere dolana kadar giriş denemeleri engellenir.
    """

    def __init__(self, user_max: int = 8, ip_max: int = 40, window: int = 15 * 60):
        self.user_max, self.ip_max, self.window = user_max, ip_max, window
        self._fails = {}
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float):
        times = [t for t in self._fails.get(key, []) if now - t < self.window]
        if times:
            self._fails[key] = times
        else:
            self._fails.pop(key, None)
        return times

    def blocked_seconds(self, ip: str, username: str) -> int:
        now = time.time()
        with self._lock:
            remaining = 0
            for key, limit in ((f"u:{username.lower()}", self.user_max), (f"i:{ip}", self.ip_max)):
                times = self._recent(key, now)
                if len(times) >= limit:
                    remaining = max(remaining, int(times[0] + self.window - now) + 1)
            return remaining

    def record_failure(self, ip: str, username: str):
        now = time.time()
        with self._lock:
            if len(self._fails) > 20000:
                for key in list(self._fails):
                    self._recent(key, now)
            self._fails.setdefault(f"u:{username.lower()}", []).append(now)
            self._fails.setdefault(f"i:{ip}", []).append(now)

    def reset(self, ip: str, username: str):
        with self._lock:
            self._fails.pop(f"u:{username.lower()}", None)


login_limiter = LoginLimiter()


def password_problem(password: str) -> Optional[str]:
    """Yeni şifre kurallarına uymuyorsa sorun kodunu döner."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return "err_pw_short"
    return None


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_session_token(user_id: int, login_at: float = None, session_version: int = 0) -> str:
    now = time.time()
    return serializer.dumps({
        "user_id": user_id,
        "login_at": login_at if login_at is not None else now,
        "last_active": now,
        "sv": session_version,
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
    area = getattr(request.state, "demo", None)
    if area is not None:
        # Demo alanında asıl oturum çerezine hiç bakılmaz; kullanıcıyı seçilen demo rolü belirler
        import demo
        return demo.current_user(area, db)
    token = request.cookies.get("session_token")
    if not token:
        return None
    data = decode_session_token(token)
    if not data:
        return None
    user_id = data.get("user_id")
    user = db.query(models.User).filter(models.User.id == user_id).first()
    # Pasif hesap veya sürümü değişmiş (iptal edilmiş) oturum geçersizdir
    if not user or not user.is_active or int(data.get("sv", 0)) != (user.session_version or 0):
        return None
    return user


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
            role="admin",
            is_master=True,
        )
        db.add(new_admin)
        db.commit()
    elif not admin_user.is_master:
        admin_user.is_master = True
        db.commit()
        