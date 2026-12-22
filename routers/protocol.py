"""Protokol & Kriterler sayfası (veritabanında saklanır; görsel yetkili bir route'tan sunulur)."""
import json
import os
import re
import shutil
from datetime import datetime
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session

import auth
import database
import models
from permissions import admin_has_project, has_project_access
from web import STATIC_DIR, templates

router = APIRouter()

PROTOCOL_IMAGE_MAX_BYTES = 5 * 1024 * 1024
PROTOCOL_TEXT_MAX = 10000


def _sniff_image_type(data: bytes) -> Optional[str]:
    """Dosya adına değil içeriğe bakar. SVG bilerek desteklenmez (içinde script çalışabilir)."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _load_protocol(project: models.Project) -> dict:
    return {
        "summary": project.protocol_summary or "",
        "inclusion": project.protocol_inclusion or "",
        "exclusion": project.protocol_exclusion or "",
        "image_url": (
            f"/project/{project.id}/protocol/image?v={project.protocol_image_version or 0}"
            if project.protocol_image_type else ""
        ),
    }


def import_legacy_protocols():
    """Eski static/protocols dosyalarını bir kez veritabanına aktarır, dosyaları yedek klasöre taşır."""
    folders = {os.path.abspath(os.path.join("static", "protocols")), os.path.join(STATIC_DIR, "protocols")}
    backup_dir = os.path.join(database.BASE_DIR, "legacy_protocols_backup")
    for folder in folders:
        if not os.path.isdir(folder):
            continue
        try:
            names = sorted(os.listdir(folder))
            handled = []
            with database.SessionLocal() as db:
                for name in names:
                    match = re.fullmatch(r"project_(\d+)\.json", name)
                    if not match:
                        continue
                    project = db.query(models.Project).filter(models.Project.id == int(match.group(1))).first()
                    if not project:
                        continue  # projesi olmayan dosyaya dokunma
                    handled.append(name)
                    handled += [n for n in names if re.fullmatch(rf"project_{project.id}_flow\.\w+", n)]
                    with open(os.path.join(folder, name), "r", encoding="utf-8") as f:
                        legacy = json.load(f)
                    if not (project.protocol_summary or project.protocol_inclusion or project.protocol_exclusion):
                        project.protocol_summary = (legacy.get("summary") or "")[:PROTOCOL_TEXT_MAX]
                        project.protocol_inclusion = (legacy.get("inclusion") or "")[:PROTOCOL_TEXT_MAX]
                        project.protocol_exclusion = (legacy.get("exclusion") or "")[:PROTOCOL_TEXT_MAX]
                    if not project.protocol_image_type:
                        for other in names:
                            if re.fullmatch(rf"project_{project.id}_flow\.(png|jpg|jpeg|webp)", other):
                                with open(os.path.join(folder, other), "rb") as f:
                                    data = f.read(PROTOCOL_IMAGE_MAX_BYTES + 1)
                                ctype = _sniff_image_type(data)
                                if ctype and len(data) <= PROTOCOL_IMAGE_MAX_BYTES:
                                    project.protocol_image = data
                                    project.protocol_image_type = ctype
                                    project.protocol_image_version = 1
                                break
                db.commit()
            if not handled:
                continue
            os.makedirs(backup_dir, exist_ok=True)
            for name in handled:
                target = os.path.join(backup_dir, name)
                if os.path.exists(target):
                    target = os.path.join(backup_dir, f"{datetime.now():%Y%m%d%H%M%S}_{name}")
                shutil.move(os.path.join(folder, name), target)
            print(f"[BKLabs] Eski protokol dosyaları veritabanına aktarıldı; yedek: {backup_dir}")
        except Exception as exc:  # başlatmayı asla engelleme
            print(f"[BKLabs] Eski protokol aktarımı atlandı: {exc}")


@router.get("/project/{project_id}/protocol", response_class=HTMLResponse)
def view_protocol(
    project_id: int,
    request: Request,
    saved: Optional[str] = None,
    error: Optional[str] = None,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not has_project_access(user, project, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    protocol = _load_protocol(project)
    inclusion_items = [line.strip() for line in protocol["inclusion"].splitlines() if line.strip()]
    exclusion_items = [line.strip() for line in protocol["exclusion"].splitlines() if line.strip()]

    return templates.TemplateResponse(
        "protocol.html",
        {
            "request": request,
            "user": user,
            "project": project,
            "protocol": protocol,
            "inclusion_items": inclusion_items,
            "exclusion_items": exclusion_items,
            "saved": saved == "1",
            "error": error,
        }
    )


@router.get("/project/{project_id}/protocol/image")
def protocol_image(project_id: int, request: Request, db: Session = Depends(database.get_db)):
    user = auth.get_current_user(request, db)
    if not user:
        return Response(status_code=401)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not has_project_access(user, project, db) or not project.protocol_image_type:
        return Response(status_code=404)

    return Response(
        content=project.protocol_image,
        media_type=project.protocol_image_type,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Cache-Control": "private, max-age=3600",
        },
    )


@router.post("/project/{project_id}/protocol/save")
async def save_protocol(
    project_id: int,
    request: Request,
    summary: str = Form(""),
    inclusion: str = Form(""),
    exclusion: str = Form(""),
    flowchart: Optional[UploadFile] = File(None),
    remove_image: Optional[str] = Form(None),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    if not admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project:
        return RedirectResponse(url="/dashboard", status_code=303)

    def back(error: Optional[str] = None):
        suffix = f"?error={quote(error)}" if error else "?saved=1"
        return RedirectResponse(url=f"/project/{project.id}/protocol{suffix}", status_code=303)

    if max(len(summary), len(inclusion), len(exclusion)) > PROTOCOL_TEXT_MAX:
        return back(f"Metin alanları en çok {PROTOCOL_TEXT_MAX} karakter olabilir.")

    new_image = None
    if flowchart and flowchart.filename:
        data = await flowchart.read(PROTOCOL_IMAGE_MAX_BYTES + 1)
        if len(data) > PROTOCOL_IMAGE_MAX_BYTES:
            return back(f"Görsel en çok {PROTOCOL_IMAGE_MAX_BYTES // (1024 * 1024)} MB olabilir.")
        ctype = _sniff_image_type(data)
        if not ctype:
            return back("Yalnızca PNG, JPG veya WEBP görsel yükleyebilirsiniz (SVG desteklenmez).")
        new_image = (data, ctype)

    project.protocol_summary = summary.strip()
    project.protocol_inclusion = inclusion.strip()
    project.protocol_exclusion = exclusion.strip()

    if new_image:
        project.protocol_image, project.protocol_image_type = new_image
        project.protocol_image_version = (project.protocol_image_version or 0) + 1
    elif remove_image == "1":
        project.protocol_image = None
        project.protocol_image_type = None
        project.protocol_image_version = (project.protocol_image_version or 0) + 1

    db.commit()
    return back()
