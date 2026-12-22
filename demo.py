"""Demo alanları: her ziyaretçiye örnek çalışmanın kendine ait, geçici bir kopyası.

- Her alan ayrı bir SQLite dosyasıdır. Hangi dosyanın açılacağını imzalı `demo_token` çerezi belirler.
- Asıl veritabanı ve asıl oturum çerezi (`session_token`) demoda hiç kullanılmaz ve değiştirilmez.
- Dosyalar sunucunun geçici klasöründedir: sunucu yeniden başlayınca veya 24 saat sonunda silinir.
"""
import hashlib
import os
import re
import secrets
import shutil
import tempfile
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Optional

from itsdangerous import BadSignature, URLSafeSerializer
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

import auth
import database
import demo_seed
import models

COOKIE = "demo_token"
LIFETIME = 24 * 3600
MAX_AREAS = 60                   # aynı anda duran demo alanı sayısı
EVICT_IDLE = 15 * 60             # yer kalmazsa en az bu kadar süredir kullanılmayan en eski alan silinir
MAX_BYTES = 15 * 1024 * 1024     # bir alanın büyüyebileceği üst sınır
ROLES = {"arastirmaci": "Araştırmacı", "koordinator": "Koordinatör", "admin": "Admin"}

_serializer = URLSafeSerializer(auth.SECRET_KEY, salt="demo-area")
_ID_RE = re.compile(r"^[0-9a-f]{32}$")
_DIR = os.path.join(
    tempfile.gettempdir(), "bklabs_demo_" + hashlib.sha256(database.BASE_DIR.encode()).hexdigest()[:12]
)
_TEMPLATE = os.path.join(_DIR, "sablon.db")
_lock = threading.Lock()
_factories: "OrderedDict[str, sessionmaker]" = OrderedDict()


class DemoFull(Exception):
    """Tüm demo alanları şu anda kullanımda."""


@dataclass(frozen=True)
class Area:
    id: str
    role: str
    created: float

    @property
    def path(self) -> str:
        return os.path.join(_DIR, f"{self.id}.db")

    @property
    def tag(self) -> str:
        """Sayfanın hangi alana ait olduğunu gösteren, gizli olmayan kısa etiket (bkz. base.html)."""
        return hashlib.sha256(self.id.encode()).hexdigest()[:10]

    @property
    def role_label(self) -> str:
        return ROLES[self.role]


def clear_all():
    """Uygulama açılışında çağrılır: önceki sürümün şemasıyla kalmış kopyalar kullanılmasın."""
    with _lock:
        _factories.clear()
        shutil.rmtree(_DIR, ignore_errors=True)


def _open(path: str) -> sessionmaker:
    engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False}, poolclass=NullPool)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _ensure_template():
    if os.path.exists(_TEMPLATE):
        return
    os.makedirs(_DIR, mode=0o700, exist_ok=True)
    draft = _TEMPLATE + ".tmp"
    if os.path.exists(draft):
        os.remove(draft)
    factory = _open(draft)
    models.Base.metadata.create_all(bind=factory.kw["bind"])
    with factory() as db:
        demo_seed.build(db)
    os.replace(draft, _TEMPLATE)


def _remove(area_id: str):
    _factories.pop(area_id, None)
    for suffix in ("", "-journal"):
        try:
            os.remove(os.path.join(_DIR, f"{area_id}.db{suffix}"))
        except FileNotFoundError:
            pass


def _make_room(now: float):
    areas = []
    for name in os.listdir(_DIR):
        area_id = name[:-3]
        if name.endswith(".db") and _ID_RE.match(area_id):
            try:
                areas.append((os.path.getmtime(os.path.join(_DIR, name)), area_id))
            except FileNotFoundError:
                continue
    areas.sort()
    for used, area_id in list(areas):
        if now - used > LIFETIME:
            _remove(area_id)
            areas.remove((used, area_id))
    while len(areas) >= MAX_AREAS:
        used, area_id = areas.pop(0)
        if now - used < EVICT_IDLE:
            raise DemoFull()
        _remove(area_id)


def create(role: str) -> Area:
    if role not in ROLES:
        raise ValueError(role)
    with _lock:
        _ensure_template()
        now = time.time()
        _make_room(now)
        area = Area(secrets.token_hex(16), role, now)
        shutil.copyfile(_TEMPLATE, area.path)
        return area


def discard(area: Area):
    with _lock:
        _remove(area.id)


def to_token(area: Area) -> str:
    return _serializer.dumps({"id": area.id, "role": area.role, "t": area.created})


def from_token(token: str) -> Optional[Area]:
    """Çerez geçerli ve alan hâlâ duruyorsa Area; aksi halde None."""
    try:
        data = _serializer.loads(token)
        area = Area(str(data["id"]), str(data["role"]), float(data["t"]))
    except (BadSignature, KeyError, TypeError, ValueError):
        return None
    if not _ID_RE.match(area.id) or area.role not in ROLES or time.time() - area.created > LIFETIME:
        return None
    try:
        if time.time() - os.path.getmtime(area.path) > 60:
            os.utime(area.path)  # son kullanım zamanı (yer açılırken en eski alan bulunur)
    except FileNotFoundError:
        return None
    return area


def is_full(area: Area) -> bool:
    try:
        return os.path.getsize(area.path) > MAX_BYTES
    except FileNotFoundError:
        return True


def session_factory(area: Area) -> sessionmaker:
    with _lock:
        factory = _factories.get(area.id)
        if factory is None:
            factory = _factories[area.id] = _open(area.path)
            while len(_factories) > MAX_AREAS:
                _factories.popitem(last=False)
        else:
            _factories.move_to_end(area.id)
        return factory


def current_user(area: Area, db) -> Optional[models.User]:
    return db.query(models.User).filter(models.User.username == demo_seed.ROLE_USERS[area.role]).first()


def restore_role_user(area: Area):
    """Role geçerken hazır kullanıcıyı eski haline getirir (demo içinde pasife alınmış veya rolü değişmiş olabilir)."""
    with session_factory(area)() as db:
        user = current_user(area, db)
        if user:
            user.is_active = True
            user.role = "researcher" if area.role == "arastirmaci" else "admin"
            db.commit()
