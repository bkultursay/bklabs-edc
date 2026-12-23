"""Protokol ve kriterler: metin, tarihli güncellemeler ve dosyalar (hepsi veritabanında; dosyalar yetkili bir route'tan sunulur)."""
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

import audit
import database
import models
import protocol_service
from guards import current_user, managed_project, member_project
from web import STATIC_DIR, templates

router = APIRouter()

FILE_MAX_BYTES = 10 * 1024 * 1024
FILES_PER_PROJECT = 10
NOTE_MAX = 2000
PROTOCOL_TEXT_MAX = 10000


def _sniff_type(data: bytes) -> Optional[str]:
    """Dosya adına değil içeriğe bakar. SVG bilerek desteklenmez (içinde script çalışabilir)."""
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _clean_name(raw: str) -> str:
    """Yol parçalarını ve denetim karakterlerini atar."""
    name = "".join(c for c in re.split(r"[\\/]", raw)[-1] if c.isprintable()).strip()
    stem, ext = os.path.splitext(name)
    return f"{stem[:100]}{ext[:10]}" or "dosya"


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
                    if not db.query(models.ProtocolFile.id).filter_by(project_id=project.id).first():
                        for other in names:
                            if re.fullmatch(rf"project_{project.id}_flow\.(png|jpg|jpeg|webp)", other):
                                with open(os.path.join(folder, other), "rb") as f:
                                    data = f.read(FILE_MAX_BYTES + 1)
                                ctype = _sniff_type(data)
                                if ctype and len(data) <= FILE_MAX_BYTES:
                                    name = "akis-semasi" + os.path.splitext(other)[1]
                                    db.add(models.ProtocolFile(project_id=project.id, name=name, content_type=ctype, data=data))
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


def _back(project_id: int, error: str = "") -> RedirectResponse:
    suffix = f"?error={quote(error)}" if error else ""
    return RedirectResponse(url=f"/project/{project_id}/protocol{suffix}", status_code=303)


@router.get("/project/{project_id}/protocol", response_class=HTMLResponse)
def view_protocol(
    project_id: int,
    request: Request,
    error: Optional[str] = None,
    user: models.User = Depends(current_user),
    project: models.Project = Depends(member_project),
    db: Session = Depends(database.get_db),
):
    def lines(text: Optional[str]) -> list:
        return [line.strip() for line in (text or "").splitlines() if line.strip()]

    notes = db.query(models.ProtocolNote).filter_by(project_id=project_id).order_by(models.ProtocolNote.id.desc()).all()
    files = db.query(models.ProtocolFile).filter_by(project_id=project_id).order_by(models.ProtocolFile.id.desc()).all()
    return templates.TemplateResponse(
        "protocol.html",
        {
            "request": request, "user": user, "project": project, "can_edit": user.role == "admin",
            "inclusion_items": lines(project.protocol_inclusion), "exclusion_items": lines(project.protocol_exclusion),
            "notes": notes, "files": files, "files_left": FILES_PER_PROJECT - len(files),
            "max_mb": FILE_MAX_BYTES // (1024 * 1024), "error": error,
        },
    )


@router.post("/project/{project_id}/protocol/save")
def save_protocol(
    project_id: int,
    summary: str = Form(""),
    inclusion: str = Form(""),
    exclusion: str = Form(""),
    user: models.User = Depends(current_user),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    if max(len(summary), len(inclusion), len(exclusion)) > PROTOCOL_TEXT_MAX:
        return _back(project_id, f"Metin alanları en çok {PROTOCOL_TEXT_MAX} karakter olabilir.")
    new = {"protocol_summary": summary, "protocol_inclusion": inclusion, "protocol_exclusion": exclusion}
    new = {k: v.replace("\r\n", "\n").strip() for k, v in new.items()}
    if any((getattr(project, k) or "").replace("\r\n", "\n") != v for k, v in new.items()):
        for k, v in new.items():
            setattr(project, k, v)
        audit.record(db, user, project_id, "protocol_edited")
        db.commit()
    return _back(project_id)


# ---- güncellemeler
@router.post("/project/{project_id}/protocol/notes/create")
def add_note(
    project_id: int,
    text: str = Form(""),
    user: models.User = Depends(current_user),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    text = text.strip()
    if len(text) > NOTE_MAX:
        return _back(project_id, f"Güncelleme en çok {NOTE_MAX} karakter olabilir.")
    if text:
        db.add(models.ProtocolNote(project_id=project_id, text=text, author_id=user.id, author_name=user.full_name))
        audit.record(db, user, project_id, "protocol_note_added", detail=text[:200])
        db.commit()
    return _back(project_id)


@router.post("/project/{project_id}/protocol/notes/{note_id}/delete")
def delete_note(
    project_id: int,
    note_id: int,
    user: models.User = Depends(current_user),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    note = db.query(models.ProtocolNote).filter_by(id=note_id, project_id=project_id).first()
    if note:
        audit.record(db, user, project_id, "protocol_note_deleted", detail=note.text[:200])
        db.delete(note)
        db.commit()
    return _back(project_id)


@router.post("/project/{project_id}/protocol/read")
def read_notes(
    project_id: int,
    note_id: int = Form(...),
    user: models.User = Depends(current_user),
    project: models.Project = Depends(member_project),
    db: Session = Depends(database.get_db),
):
    protocol_service.mark_read(db, user, project, note_id)
    db.commit()
    return RedirectResponse(url=f"/project/{project_id}", status_code=303)


# ---- dosyalar
@router.post("/project/{project_id}/protocol/files/create")
async def add_file(
    project_id: int,
    upload: Optional[UploadFile] = File(None),
    user: models.User = Depends(current_user),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    if not upload or not upload.filename:
        return _back(project_id)
    if db.query(models.ProtocolFile.id).filter_by(project_id=project_id).count() >= FILES_PER_PROJECT:
        return _back(project_id, f"Bir çalışmada en çok {FILES_PER_PROJECT} dosya olabilir. Önce eski bir dosyayı kaldırın.")
    data = await upload.read(FILE_MAX_BYTES + 1)
    if len(data) > FILE_MAX_BYTES:
        return _back(project_id, f"Dosya en çok {FILE_MAX_BYTES // (1024 * 1024)} MB olabilir.")
    ctype = _sniff_type(data)
    if not ctype:
        return _back(project_id, "Yalnızca PDF, PNG, JPG veya WEBP yükleyebilirsiniz.")
    name = _clean_name(upload.filename)
    db.add(models.ProtocolFile(project_id=project_id, name=name, content_type=ctype, data=data))
    audit.record(db, user, project_id, "protocol_file_added", detail=name)
    db.commit()
    return _back(project_id)


@router.get("/project/{project_id}/protocol/files/{file_id}")
def open_file(
    project_id: int,
    file_id: int,
    project: models.Project = Depends(member_project),
    db: Session = Depends(database.get_db),
):
    file = db.query(models.ProtocolFile).filter_by(id=file_id, project_id=project_id).first()
    if not file:
        return Response(status_code=404)
    # sandbox tarayıcının PDF görüntüleyicisini kapatır; PDF'te yalnızca dış kaynaklar engellenir
    policy = "default-src 'none'; style-src 'unsafe-inline'; object-src 'self'"
    if file.content_type != "application/pdf":
        policy = "default-src 'none'; sandbox"
    return Response(
        content=file.data, media_type=file.content_type,
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{quote(file.name)}",
            "X-Content-Type-Options": "nosniff", "Content-Security-Policy": policy,
            "Cache-Control": "private, max-age=3600",
        },
    )


@router.post("/project/{project_id}/protocol/files/{file_id}/delete")
def delete_file(
    project_id: int,
    file_id: int,
    user: models.User = Depends(current_user),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    file = db.query(models.ProtocolFile).filter_by(id=file_id, project_id=project_id).first()
    if file:
        audit.record(db, user, project_id, "protocol_file_deleted", detail=file.name)
        db.delete(file)
        db.commit()
    return _back(project_id)
