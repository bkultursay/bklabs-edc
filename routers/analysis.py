"""Analiz sayfası: seçimleri doğrular, motoru çalıştırır, sonucu ekrana veya dosyaya verir. Hiçbir sonuç saklanmaz."""
import json

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from sqlalchemy.orm import object_session, Session

import analysis_data
import analysis_export
import analysis_rcode
import analysis_request
import database
import demo_tour
import models
import visit_service
from analysis_data import AnalysisError
from analysis_text import Words
from guards import analysis_project, current_user
from permissions import can_analyze
from web import templates

router = APIRouter()
# Sol menü: bağlantı yalnızca izni olana gösterilir
templates.env.globals["can_analyze"] = lambda user, project: can_analyze(user, project, object_session(project))

MAX_BODY = 64 * 1024
FILES = {
    "docx": (analysis_export.to_docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    "xlsx": (analysis_export.to_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
}


@router.get("/project/{project_id}/analysis", response_class=HTMLResponse)
def analysis_page(
    project_id: int,
    request: Request,
    user: models.User = Depends(current_user),
    project: models.Project = Depends(analysis_project),
    db: Session = Depends(database.get_db),
):
    plan = visit_service.schedule(db, project)
    visits = visit_service.active_visits(project, plan)
    return templates.TemplateResponse(
        "analysis.html",
        {
            "request": request, "user": user, "project": project,
            "setup": {
                "project": project.id,
                "space": request.state.demo.tag if getattr(request.state, "demo", None) else "",
                "visits": [{"id": v.id, "name": v.name} for v in visits],
                "variables": analysis_data.catalogue(project, plan),
                "examples": demo_tour.examples(project, visits) if getattr(request.state, "demo", None) else {},
            },
        },
    )


async def _body(request: Request) -> dict:
    raw = await request.body()
    try:
        data = json.loads(raw) if len(raw) <= MAX_BODY else None
    except ValueError:
        data = None
    return data if isinstance(data, dict) else {}


def _report(db: Session, project: models.Project, data: dict) -> tuple:
    w = Words(str(data.get("lang")))
    return analysis_request.run(db, project, data, w), w


def _wrong_space(request: Request, data: dict) -> bool:
    """Sayfa açıkken başka sekmede demoya girilmiş veya çıkılmışsa öteki veritabanının sonucu gösterilmesin."""
    area = getattr(request.state, "demo", None)
    return data.get("space") != (area.tag if area else "")


@router.post("/project/{project_id}/analysis/run")
def run_analysis(
    project_id: int,
    request: Request,
    project: models.Project = Depends(analysis_project),
    data: dict = Depends(_body),
    db: Session = Depends(database.get_db),
):
    if _wrong_space(request, data):
        return JSONResponse({"error": "Bu tarayıcıda demo alanı açıldı veya kapandı. Sayfayı yenileyin."}, status_code=409)
    try:
        report, _ = _report(db, project, data)
    except AnalysisError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return JSONResponse(report.as_dict())


@router.post("/project/{project_id}/analysis/derive")
def preview_derived(
    project_id: int,
    request: Request,
    project: models.Project = Depends(analysis_project),
    data: dict = Depends(_body),
    db: Session = Depends(database.get_db),
):
    """Türetme penceresi için gruplar, sınırlar ve hasta sayıları. Tanım kaydedilmez."""
    if _wrong_space(request, data):
        return JSONResponse({"error": "Bu tarayıcıda demo alanı açıldı veya kapandı. Sayfayı yenileyin."}, status_code=409)
    try:
        study = analysis_data.Study(db, project, Words("tr"), data.get("derived"))
        return JSONResponse(study.preview(str(data.get("id"))))
    except AnalysisError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)


@router.post("/project/{project_id}/analysis/code")
def analysis_code(
    project_id: int,
    request: Request,
    project: models.Project = Depends(analysis_project),
    data: dict = Depends(_body),
    db: Session = Depends(database.get_db),
):
    """Ekrandaki analizin R kodu ve yapay zekâ asistanına yapıştırılacak metin (hasta verisi içermez)."""
    if _wrong_space(request, data):
        return JSONResponse({"error": "Bu tarayıcıda demo alanı açıldı veya kapandı. Sayfayı yenileyin."}, status_code=409)
    try:
        req = analysis_request.Request(db, project, data, Words(str(data.get("lang"))))
        code, made = analysis_rcode.script(req, analysis_request.report(req))
        return JSONResponse({"code": code, "prompt": analysis_rcode.prompt(code, made)})
    except AnalysisError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)


@router.post("/project/{project_id}/analysis/download/{kind}")
def download_analysis(
    project_id: int,
    kind: str,
    request: Request,
    project: models.Project = Depends(analysis_project),
    data: dict = Depends(_body),
    db: Session = Depends(database.get_db),
):
    if kind not in FILES:
        return JSONResponse({"error": "Bilinmeyen dosya türü."}, status_code=404)
    if _wrong_space(request, data):
        return JSONResponse({"error": "Bu tarayıcıda demo alanı açıldı veya kapandı. Sayfayı yenileyin."}, status_code=409)
    try:
        report, w = _report(db, project, data)
        if not report.tables:
            raise AnalysisError("İndirilecek tablo yok.")
    except AnalysisError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    convert, mime = FILES[kind]
    return Response(convert(report, w), media_type=mime,
                    headers={"Content-Disposition": f'attachment; filename="bklabs-analiz.{kind}"', "Cache-Control": "no-store"})
