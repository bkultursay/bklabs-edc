from fastapi import Request, Depends
from sqlalchemy.orm import Session
from passlib.context import CryptContext
from itsdangerous import URLSafeSerializer, BadSignature
from database import get_db
import models

# Şifre hashleme motoru (ekstra C derlemesi gerektirmeyen güvenli standart)
pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")

# Tarayıcı çerezini (cookie) imzalamak için gizli anahtar
SECRET_KEY = "klinik-edc-gizli-oturum-anahtari-2026"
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
        new_admin = models.User(
            username="admin",
            email="admin@klinikedc.local",
            password_hash=hash_password("3687765a"),
            full_name="Proje Koordinatörü",
            role="admin"
        )
        db.add(new_admin)
        db.commit()
        