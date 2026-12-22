"""Dışa aktarma (.zip) (yalnızca yetkili yöneticiler, yalnızca kilitli veriler). Dosya içeriği: export_service.py"""
from datetime import datetime
from typing import List
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form
from fastapi.responses import RedirectResponse, Response
from sqlalchemy.orm import selectinload, Session

import database
import export_service
import models
import visit_service
from guards import managed_project

router = APIRouter()


@router.post("/project/{project_id}/export")
def export_project_zip(
    project_id: int,
    export_mode: str = Form("selected"),
    case_ids: List[int] = Form(default=[]),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    def back(error: str):
        return RedirectResponse(url=f"/project/{project_id}/cases?error={quote(error)}", status_code=303)

    active_ids = [v.id for v in visit_service.active_visits(project, visit_service.schedule(db, project))]
    query = db.query(models.Case).filter(
        models.Case.project_id == project_id, models.Case.locks.any(models.VisitLock.visit_id.in_(active_ids))
    )
    if export_mode == "selected":
        if not case_ids:
            return back("İndirmek için en az bir kilitli vaka seçmelisiniz.")
        query = query.filter(models.Case.id.in_(case_ids))
    cases = (
        query.options(selectinload(models.Case.values), selectinload(models.Case.locks))
        .order_by(models.Case.id.asc()).all()
    )
    if not cases:
        return back("Dışa aktarılacak kilitli vaka bulunamadı.")

    name = "".join(ch if ch.isascii() and (ch.isalnum() or ch in "-_") else "_" for ch in project.title.lower()).strip("_")
    filename = f"bklabs_{name or 'export'}_{datetime.now():%Y%m%d_%H%M}.zip"
    return Response(
        export_service.build_zip(db, project, cases),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
