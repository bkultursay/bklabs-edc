"""BKLabs Clinical EDC: uygulamayı kurar ve parçaları birbirine bağlar.

Sayfa kodları routers/, yetki kuralları permissions.py, ortak web yardımcıları web.py içindedir.
"""
from fastapi import FastAPI

import auth
import database
import demo
import models
from guards import AccessDenied, redirect_denied
from middleware import csrf_origin_middleware, demo_middleware, refresh_session_middleware
from routers import (
    accounts,
    analysis,
    audit_log,
    builder,
    cases,
    dashboard,
    demo_area,
    export,
    help,
    login,
    members,
    overview,
    own_data,
    profile,
    protocol,
    visits,
)
from web import STATIC_DIR, SafeStaticFiles

# Veritabanı tablolarını oluştur, varsayılan admin hesabını hazırla, eski protokol dosyalarını aktar
models.Base.metadata.create_all(bind=database.engine)
database.run_migrations()
with database.SessionLocal() as db:
    auth.ensure_admin_exists(db)
protocol.import_legacy_protocols()
demo.clear_all()

app = FastAPI(title="BKLabs Clinical EDC")
app.mount("/static", SafeStaticFiles(directory=STATIC_DIR), name="static")

# Son eklenen ara katman en dışta çalışır; sırayı değiştirmeyin (403 yanıtı da güvenlik başlıklarını alır)
app.middleware("http")(demo_middleware)
app.middleware("http")(csrf_origin_middleware)
app.middleware("http")(refresh_session_middleware)

app.add_exception_handler(AccessDenied, redirect_denied)  # guards.py: yetkisiz istek -> yönlendirme

for module in (
    login, demo_area, dashboard, overview, members, accounts, profile, help, protocol, audit_log, builder, visits, cases, export,
    analysis, own_data,
):
    app.include_router(module.router)
