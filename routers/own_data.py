"""Kendi verim: kullanıcının kendi dosyasıyla analiz. Giriş yapmış her üyeye açıktır; hiçbir şey saklanmaz (own_data.py)."""
import json
import threading
from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from sqlalchemy.orm import Session

import analysis_export
import analysis_rcode
import analysis_request
import database
import models
import own_data
from analysis_data import AnalysisError
from analysis_text import Words
from guards import current_user
from permissions import can_analyze, has_project_access
from web import templates

router = APIRouter()
_slots = threading.BoundedSemaphore(2)      # büyük dosyalar aynı anda gelirse bellek dolmasın


@router.get("/kendi-verim", response_class=HTMLResponse)
def own_data_page(request: Request, p: Optional[int] = None, user: models.User = Depends(current_user), db: Session = Depends(database.get_db)):
    """p: menüde açık kalacak çalışma"""
    project = db.query(models.Project).filter(models.Project.id == p).first() if p else None
    if project and not has_project_access(user, project, db):
        project = None
    return templates.TemplateResponse("own_data.html", {
        "request": request, "user": user, "project": project, "may_analyze_study": bool(project) and can_analyze(user, project, db),
        "setup": {"demo": bool(getattr(request.state, "demo", None)), "sample": f"/static/ornek/{own_data.SAMPLE_FILE}"},
    })


async def _body(request: Request) -> dict:
    """Gövde büyükse sonuna kadar okunmadan bırakılır."""
    raw = bytearray()
    async for part in request.stream():
        raw += part
        if len(raw) > own_data.MAX_BODY:
            return {"too_big": True}
    try:
        data = json.loads(raw)
    except ValueError:
        data = None
    return data if isinstance(data, dict) else {}


def _answer(request: Request, data: dict, make):
    """Dosyayı denetler, make(istek verisi, dosya) sonucunu döndürür; hata metnini kullanıcıya iletir."""
    try:
        if data.get("too_big"):
            raise AnalysisError("Seçtiğiniz sütunlar bir analiz için çok büyük. Daha az değişken seçin.")
        with _slots:
            file = own_data.OwnFile(data.get("file"))
            if getattr(request.state, "demo", None) and (file.name, file.rows) != (own_data.SAMPLE_FILE, own_data.SAMPLE_ROWS):
                return JSONResponse({"error": "Demoda yalnızca örnek dosya kullanılabilir."}, status_code=403)
            return make(file)
    except AnalysisError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)


def _request(data: dict, file: own_data.OwnFile) -> analysis_request.Request:
    return analysis_request.Request(None, None, data, Words(str(data.get("lang")), own=True), lambda w, derived: own_data.OwnStudy(file, w, derived))


def _report(data: dict, file: own_data.OwnFile):
    req = _request(data, file)
    report = analysis_request.report(req)
    report.source = req.w("source", t=file.name)
    return req, report


@router.post("/kendi-verim/run")
def run_own(request: Request, user: models.User = Depends(current_user), data: dict = Depends(_body)):
    return _answer(request, data, lambda file: JSONResponse(_report(data, file)[1].as_dict()))


@router.post("/kendi-verim/derive")
def derive_own(request: Request, user: models.User = Depends(current_user), data: dict = Depends(_body)):
    return _answer(request, data, lambda file: JSONResponse(
        own_data.OwnStudy(file, Words("tr", own=True), data.get("derived")).preview(str(data.get("id")))))


@router.post("/kendi-verim/code")
def code_own(request: Request, user: models.User = Depends(current_user), data: dict = Depends(_body)):
    def make(file):
        code, made = analysis_rcode.script(*_report(data, file))
        return JSONResponse({"code": code, "prompt": analysis_rcode.prompt(code, made)})
    return _answer(request, data, make)


@router.post("/kendi-verim/download/{kind}")
def download_own(kind: str, request: Request, user: models.User = Depends(current_user), data: dict = Depends(_body)):
    def make(file):
        if kind not in ("docx", "xlsx"):
            return JSONResponse({"error": "Bilinmeyen dosya türü."}, status_code=404)
        req, report = _report(data, file)
        if not report.tables:
            raise AnalysisError("İndirilecek tablo yok.")
        content, mime = analysis_export.download(kind, report, req.w)
        return Response(content, media_type=mime, headers={"Content-Disposition": f'attachment; filename="bklabs-analiz.{kind}"', "Cache-Control": "no-store"})
    return _answer(request, data, make)
