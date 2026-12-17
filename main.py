import io
import csv
import json
import math
from datetime import date
from urllib.parse import quote
from sqlalchemy import and_, or_
import zipfile
import pandas as pd
import stats_engine
from datetime import datetime
from typing import List, Optional
from fastapi import FastAPI, Request, Form, Depends, Query, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

import database
import models
import auth

# Veritabanı tablolarını oluştur ve varsayılan admin hesabını hazırla
models.Base.metadata.create_all(bind=database.engine)
database.run_migrations()
with database.SessionLocal() as db:
    auth.ensure_admin_exists(db)

app = FastAPI(title="BKLabs Clinical EDC")
import os
import sys

if getattr(sys, 'frozen', False):
    RESOURCE_DIR = sys._MEIPASS
else:
    RESOURCE_DIR = os.path.dirname(os.path.abspath(__file__))

templates = Jinja2Templates(directory=os.path.join(RESOURCE_DIR, "templates"))



def _get_user_initials(full_name: str) -> str:
    parts = [p.strip() for p in full_name.split() if p.strip()]
    if not parts:
        return "xx"
    tr_map = str.maketrans("ÇĞİÖŞÜçğıöşü", "cgiosucgiosu")
    initials = "".join([p[0] for p in parts]).translate(tr_map).lower()
    return initials


def _has_project_access(user: models.User, project: models.Project, db: Session) -> bool:
    if user.role == "admin":
        return True
    member = (
        db.query(models.ProjectMember)
        .filter(models.ProjectMember.project_id == project.id, models.ProjectMember.user_id == user.id)
        .first()
    )
    return member is not None


def _visible_cases(user: models.User, project: models.Project, db: Session):
    """Kullanıcının bu projede görebileceği vakalar. Vaka okuyan her yer bunu kullanmalı.
    - Admin: hepsi
    - Araştırmacı: kendi merkezinin vakaları (+ henüz merkeze bağlanmamış kendi vakaları)
    - Admin merkezler arası görünümü açtıysa: projedeki tüm vakalar
    """
    query = db.query(models.Case).filter(models.Case.project_id == project.id)
    if user.role == "admin" or project.allow_peer_view:
        return query
    own_unassigned = and_(models.Case.created_by == user.id, models.Case.center.is_(None))
    if user.center:
        return query.filter(or_(models.Case.center == user.center, own_unassigned))
    return query.filter(own_unassigned)


# 1. ANA SAYFA VE GİRİŞ / KAYIT EKRANI
@app.get("/", response_class=HTMLResponse)
def root(request: Request, db: Session = Depends(database.get_db)):
    user = auth.get_current_user(request, db)
    if user:
        return RedirectResponse(url="/dashboard", status_code=303)
    return templates.TemplateResponse("login.html", {"request": request})


@app.post("/login", response_class=HTMLResponse)
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(database.get_db)
):
    user = db.query(models.User).filter(models.User.username == username.strip()).first()
    if not user or not auth.verify_password(password, user.password_hash):
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "Kullanıcı adı veya şifre hatalı."}
        )

    token = auth.create_session_token(user.id)
    response = RedirectResponse(url="/dashboard", status_code=303)
    response.set_cookie(key="session_token", value=token, httponly=True, samesite="lax")
    return response


@app.post("/register", response_class=HTMLResponse)
def register(
    request: Request,
    full_name: str = Form(...),
    email: str = Form(...),
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(database.get_db)
):
    clean_username = username.strip()
    clean_email = email.strip().lower()

    existing_user = db.query(models.User).filter(
        (models.User.username == clean_username) | (models.User.email == clean_email)
    ).first()

    if existing_user:
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "Bu kullanıcı adı veya e-posta zaten kayıtlı."}
        )

    new_user = models.User(
        full_name=full_name.strip(),
        email=clean_email,
        username=clean_username,
        password_hash=auth.hash_password(password),
        role="researcher"
    )
    db.add(new_user)
    db.commit()

    return templates.TemplateResponse(
        "login.html",
        {"request": request, "success": "Kaydınız oluşturuldu. Kullanıcı adı ve şifrenizle giriş yapabilirsiniz."}
    )


@app.get("/logout")
def logout():
    response = RedirectResponse(url="/", status_code=303)
    response.delete_cookie("session_token")
    return response


# 2. KONTROL PANELİ (DASHBOARD)
@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(database.get_db)):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    if user.role == "admin":
        projects = db.query(models.Project).order_by(models.Project.created_at.desc()).all()
        all_users = db.query(models.User).order_by(models.User.created_at.desc()).all()
    else:
        projects = (
            db.query(models.Project)
            .join(models.ProjectMember)
            .filter(models.ProjectMember.user_id == user.id)
            .order_by(models.Project.created_at.desc())
            .all()
        )
        all_users = []

    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "user": user,
            "projects": projects,
            "all_users": all_users
        }
    )


# 3. YENİ PROJE OLUŞTURMA (SADECE ADMIN)
@app.post("/projects/create")
def create_project(
    request: Request,
    title: str = Form(...),
    allow_peer_view: Optional[str] = Form(None),
    is_longitudinal: Optional[str] = Form(None),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)

    new_project = models.Project(
        title=title.strip(),
        allow_peer_view=(allow_peer_view == "true"),
        is_longitudinal=(is_longitudinal == "true")
    )
    db.add(new_project)
    db.commit()
    db.refresh(new_project)

    default_visit = models.Visit(project_id=new_project.id, name="Ana Form", order_index=1)
    db.add(default_visit)
    db.commit()

    return RedirectResponse(url="/dashboard", status_code=303)


# 4. PROJE ÜYELERİNİ GÜNCELLEME (SADECE ADMIN)
@app.post("/projects/{project_id}/members")
def update_project_members(
    project_id: int,
    request: Request,
    user_ids: List[int] = Form(default=[]),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)

    db.query(models.ProjectMember).filter(models.ProjectMember.project_id == project_id).delete()
    for uid in user_ids:
        db.add(models.ProjectMember(project_id=project_id, user_id=uid))

    db.commit()
    return RedirectResponse(url="/dashboard", status_code=303)


@app.post("/projects/{project_id}/cross-center")
def toggle_cross_center(project_id: int, request: Request, db: Session = Depends(database.get_db)):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if project:
        project.allow_peer_view = not project.allow_peer_view
        db.commit()
    return RedirectResponse(url="/dashboard", status_code=303)


@app.post("/users/{user_id}/center")
def update_user_center(
    user_id: int,
    request: Request,
    center: str = Form(""),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)

    target = db.query(models.User).filter(models.User.id == user_id).first()
    if target:
        target.center = " ".join(center.split()) or None
        if target.center:
            # Kullanıcının daha önce girdiği, henüz merkezi olmayan vakalar bu merkeze bağlanır
            db.query(models.Case).filter(
                models.Case.created_by == target.id, models.Case.center.is_(None)
            ).update({"center": target.center}, synchronize_session=False)
        db.commit()
    return RedirectResponse(url="/dashboard#users", status_code=303)


# ==============================================================================
# 5. DİNAMİK FORM OLUŞTURUCU (FORM BUILDER) - SADECE ADMIN
# ==============================================================================

def _build_choices_json(var_type: str, display_style: str, codes: List[str], labels: List[str]) -> Optional[str]:
    if var_type != "single_choice":
        return None
    options = []
    for c, l in zip(codes, labels):
        if str(c).strip() != "" and l.strip() != "":
            options.append({"code": int(c), "label": l.strip()})
    return json.dumps({"style": display_style, "options": options}, ensure_ascii=False)


@app.get("/project/{project_id}/builder", response_class=HTMLResponse)
def form_builder(
    project_id: int,
    request: Request,
    section_id: Optional[int] = None,
    error: Optional[str] = None,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project:
        return RedirectResponse(url="/dashboard", status_code=303)

    for sec in project.sections:
        for v in sec.variables:
            if v.choices_json:
                parsed = json.loads(v.choices_json)
                v.parsed_choices = parsed
                v.choices_summary = ", ".join([f"{o['code']}={o['label']}" for o in parsed.get("options", [])])
            else:
                v.parsed_choices = None
                v.choices_summary = ""

    active_section = None
    if project.sections:
        if section_id:
            active_section = next((s for s in project.sections if s.id == section_id), project.sections[0])
        else:
            active_section = project.sections[0]

    archived_vars = (
        db.query(models.Variable)
        .join(models.Section)
        .filter(
            models.Section.project_id == project_id,
            or_(models.Variable.is_archived == True, models.Section.is_archived == True),
        )
        .order_by(models.Variable.id)
        .all()
    )

    vars_dict = {}
    if active_section:
        for v in active_section.variables:
            vars_dict[v.id] = {
                "id": v.id,
                "label": v.label,
                "var_name": v.var_name,
                "var_type": v.var_type,
                "unit": v.unit,
                "min_val": v.min_val,
                "max_val": v.max_val,
                "parsed_choices": v.parsed_choices
            }

    return templates.TemplateResponse(
        "form_builder.html",
        {
            "request": request,
            "user": user,
            "project": project,
            "active_section": active_section,
            "variables_json": json.dumps(vars_dict, ensure_ascii=False),
            "archived_vars": archived_vars,
            "error": error
        }
    )


@app.post("/project/{project_id}/sections/create")
def create_section(
    project_id: int,
    request: Request,
    title: str = Form(...),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)

    max_order = db.query(models.Section).filter(models.Section.project_id == project_id).count()
    new_sec = models.Section(project_id=project_id, title=title.strip(), order_index=max_order + 1)
    db.add(new_sec)
    db.commit()
    db.refresh(new_sec)

    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={new_sec.id}", status_code=303)


@app.post("/project/{project_id}/sections/{section_id}/move")
def move_section(
    project_id: int,
    section_id: int,
    direction: str = Form(...),
    request: Request = None,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)

    sections = db.query(models.Section).filter(models.Section.project_id == project_id).order_by(models.Section.order_index).all()
    idx = next((i for i, s in enumerate(sections) if s.id == section_id), None)

    if idx is not None:
        if direction == "left" and idx > 0:
            sections[idx].order_index, sections[idx - 1].order_index = sections[idx - 1].order_index, sections[idx].order_index
        elif direction == "right" and idx < len(sections) - 1:
            sections[idx].order_index, sections[idx + 1].order_index = sections[idx + 1].order_index, sections[idx].order_index
        db.commit()

    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={section_id}", status_code=303)


def _variable_has_data(var_id: int, db: Session) -> bool:
    return (
        db.query(models.CaseValue)
        .filter(
            models.CaseValue.variable_id == var_id,
            models.CaseValue.value.isnot(None),
            models.CaseValue.value != "",
        )
        .first()
        is not None
    )


def _remove_variable(var: models.Variable, db: Session):
    """Verisi olan değişken arşivlenir, hiç verisi olmayan gerçekten silinir."""
    if _variable_has_data(var.id, db):
        var.is_archived = True
    else:
        db.query(models.CaseValue).filter(models.CaseValue.variable_id == var.id).delete()
        db.delete(var)


@app.post("/project/{project_id}/sections/{section_id}/delete")
def delete_section(
    project_id: int,
    section_id: int,
    request: Request,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)

    sec = db.query(models.Section).filter(models.Section.id == section_id, models.Section.project_id == project_id).first()
    if sec:
        for var in db.query(models.Variable).filter(models.Variable.section_id == sec.id).all():
            _remove_variable(var, db)
        db.flush()
        remaining = db.query(models.Variable).filter(models.Variable.section_id == sec.id).count()
        if remaining:
            sec.is_archived = True
        else:
            db.expire(sec, ["variables"])
            db.delete(sec)
        db.commit()

    return RedirectResponse(url=f"/project/{project_id}/builder", status_code=303)


@app.post("/project/{project_id}/sections/{section_id}/variables/create")
def create_variable(
    project_id: int,
    section_id: int,
    request: Request,
    label: str = Form(...),
    var_name: str = Form(...),
    var_type: str = Form(...),
    unit: Optional[str] = Form(None),
    min_val: Optional[str] = Form(None),
    max_val: Optional[str] = Form(None),
    display_style: str = Form("radio"),
    choice_codes: List[str] = Form(default=[]),
    choice_labels: List[str] = Form(default=[]),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)

    clean_var_name = var_name.strip().lower()

    existing = (
        db.query(models.Variable)
        .join(models.Section)
        .filter(
            models.Section.project_id == project_id,
            models.Section.is_archived == False,
            models.Variable.is_archived == False,
            models.Variable.var_name == clean_var_name,
        )
        .first()
    )
    if existing:
        return RedirectResponse(
            url=f"/project/{project_id}/builder?section_id={section_id}&error=Bu+degisken+kodu+({clean_var_name})+projede+zaten+mevcut.",
            status_code=303
        )

    max_order = db.query(models.Variable).filter(models.Variable.section_id == section_id).count()
    parsed_min = float(min_val) if min_val and min_val.strip() != "" else None
    parsed_max = float(max_val) if max_val and max_val.strip() != "" else None

    new_var = models.Variable(
        section_id=section_id,
        label=label.strip(),
        var_name=clean_var_name,
        var_type=var_type,
        unit=unit.strip() if unit and var_type == "numeric" else None,
        min_val=parsed_min if var_type == "numeric" else None,
        max_val=parsed_max if var_type == "numeric" else None,
        choices_json=_build_choices_json(var_type, display_style, choice_codes, choice_labels),
        order_index=max_order + 1
    )
    db.add(new_var)
    db.commit()

    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={section_id}", status_code=303)


@app.post("/project/{project_id}/variables/{var_id}/edit")
def edit_variable(
    project_id: int,
    var_id: int,
    request: Request,
    label: str = Form(...),
    var_name: str = Form(...),
    var_type: str = Form(...),
    unit: Optional[str] = Form(None),
    min_val: Optional[str] = Form(None),
    max_val: Optional[str] = Form(None),
    display_style: str = Form("radio"),
    choice_codes: List[str] = Form(default=[]),
    choice_labels: List[str] = Form(default=[]),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)

    var = db.query(models.Variable).filter(models.Variable.id == var_id).first()
    if not var:
        return RedirectResponse(url=f"/project/{project_id}/builder", status_code=303)

    clean_var_name = var_name.strip().lower()
    duplicate = (
        db.query(models.Variable)
        .join(models.Section)
        .filter(
            models.Section.project_id == project_id,
            models.Section.is_archived == False,
            models.Variable.is_archived == False,
            models.Variable.var_name == clean_var_name,
            models.Variable.id != var_id
        )
        .first()
    )
    if duplicate:
        return RedirectResponse(
            url=f"/project/{project_id}/builder?section_id={var.section_id}&error=Bu+degisken+kodu+({clean_var_name})+baska+bir+degiskende+kullaniliyor.",
            status_code=303
        )

    var.label = label.strip()
    var.var_name = clean_var_name
    var.var_type = var_type
    var.unit = unit.strip() if unit and var_type == "numeric" else None
    var.min_val = float(min_val) if min_val and min_val.strip() != "" and var_type == "numeric" else None
    var.max_val = float(max_val) if max_val and max_val.strip() != "" and var_type == "numeric" else None
    var.choices_json = _build_choices_json(var_type, display_style, choice_codes, choice_labels)

    db.commit()
    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={var.section_id}", status_code=303)


@app.post("/project/{project_id}/variables/{var_id}/move")
def move_variable(
    project_id: int,
    var_id: int,
    direction: str = Form(...),
    request: Request = None,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)

    var = db.query(models.Variable).filter(models.Variable.id == var_id).first()
    if not var:
        return RedirectResponse(url=f"/project/{project_id}/builder", status_code=303)

    variables = db.query(models.Variable).filter(models.Variable.section_id == var.section_id).order_by(models.Variable.order_index).all()
    idx = next((i for i, item in enumerate(variables) if item.id == var_id), None)

    if idx is not None:
        if direction == "up" and idx > 0:
            variables[idx].order_index, variables[idx - 1].order_index = variables[idx - 1].order_index, variables[idx].order_index
        elif direction == "down" and idx < len(variables) - 1:
            variables[idx].order_index, variables[idx + 1].order_index = variables[idx + 1].order_index, variables[idx].order_index
        db.commit()

    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={var.section_id}", status_code=303)


@app.post("/project/{project_id}/variables/{var_id}/delete")
def delete_variable(
    project_id: int,
    var_id: int,
    request: Request,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)

    var = (
        db.query(models.Variable)
        .join(models.Section)
        .filter(models.Variable.id == var_id, models.Section.project_id == project_id)
        .first()
    )
    if not var:
        return RedirectResponse(url=f"/project/{project_id}/builder", status_code=303)

    sec_id = var.section_id
    _remove_variable(var, db)
    db.commit()

    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={sec_id}", status_code=303)


@app.post("/project/{project_id}/variables/{var_id}/restore")
def restore_variable(
    project_id: int,
    var_id: int,
    request: Request,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)

    var = (
        db.query(models.Variable)
        .join(models.Section)
        .filter(models.Variable.id == var_id, models.Section.project_id == project_id)
        .first()
    )
    if not var:
        return RedirectResponse(url=f"/project/{project_id}/builder", status_code=303)

    clash = (
        db.query(models.Variable)
        .join(models.Section)
        .filter(
            models.Section.project_id == project_id,
            models.Section.is_archived == False,
            models.Variable.is_archived == False,
            models.Variable.var_name == var.var_name,
            models.Variable.id != var.id,
        )
        .first()
    )
    if clash:
        msg = f"Aynı kodla ({var.var_name}) aktif bir değişken var. Geri yüklemeden önce onun kodunu değiştirin."
        return RedirectResponse(url=f"/project/{project_id}/builder?error={quote(msg)}", status_code=303)

    var.is_archived = False
    var.section.is_archived = False
    db.commit()
    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={var.section_id}", status_code=303)


# ==============================================================================
# 6. VAKA LİSTESİ, VERİ GİRİŞİ VE KİLİTLEME (ADMIN + ARAŞTIRMACILAR)
# ==============================================================================

@app.get("/project/{project_id}/cases", response_class=HTMLResponse)
def list_cases(
    project_id: int,
    request: Request,
    error: Optional[str] = None,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not _has_project_access(user, project, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    cases = _visible_cases(user, project, db).order_by(models.Case.id.asc()).all()

    total_vars = sum(len(sec.variables) for sec in project.sections)
    users_map = {u.id: u.full_name for u in db.query(models.User).all()}

    cases_data = []
    locked_count = 0
    total_filled_all_cases = 0

    # Bölüm bazlı genel doluluk takibi (en eksik bölümü bulmak için)
    sec_filled_totals = {sec.id: 0 for sec in project.sections}

    for c in cases:
        if c.is_locked:
            locked_count += 1

        val_map = {
            val.variable_id: val.value
            for val in c.values
            if val.value is not None and str(val.value).strip() != ""
        }

        section_cells = []
        case_filled = 0

        for sec in project.sections:
            sec_total = len(sec.variables)
            sec_filled = sum(1 for v in sec.variables if v.id in val_map)
            case_filled += sec_filled
            sec_filled_totals[sec.id] += sec_filled

            if sec_total > 0 and sec_filled == sec_total:
                cell_status = "complete"
            elif sec_filled > 0:
                cell_status = "partial"
            else:
                cell_status = "empty"

            section_cells.append({
                "section_id": sec.id,
                "section_title": sec.title,
                "filled": sec_filled,
                "total": sec_total,
                "status": cell_status
            })

        total_filled_all_cases += case_filled
        cases_data.append({
            "case": c,
            "creator_name": users_map.get(c.created_by, "Bilinmiyor"),
            "section_cells": section_cells,
            "can_edit": (user.role == "admin" or c.created_by == user.id)
        })

    # 4 kompakt özet kartı hesaplamaları
    total_cases = len(cases)
    max_possible_cells = total_cases * total_vars
    overall_percent = int(round((total_filled_all_cases / max_possible_cells) * 100)) if max_possible_cells > 0 else 0

    lowest_section_name = "-"
    lowest_section_pct = None
    if total_cases > 0 and project.sections:
        active_secs = [s for s in project.sections if len(s.variables) > 0]
        if active_secs:
            lowest_sec = min(
                active_secs,
                key=lambda s: sec_filled_totals[s.id] / (total_cases * len(s.variables))
            )
            lowest_section_name = lowest_sec.title
            lowest_section_pct = int(round((sec_filled_totals[lowest_sec.id] / (total_cases * len(lowest_sec.variables))) * 100))

    stats = {
        "total_cases": total_cases,
        "locked_cases": locked_count,
        "overall_percent": overall_percent,
        "lowest_section_name": lowest_section_name,
        "lowest_section_pct": lowest_section_pct
    }

    return templates.TemplateResponse(
        "cases_list.html",
        {
            "request": request,
            "user": user,
            "project": project,
            "cases_data": cases_data,
            "stats": stats,
            "user_initials": _get_user_initials(user.full_name),
            "error": error
        }
    )


@app.post("/project/{project_id}/cases/create")
def create_case(
    project_id: int,
    request: Request,
    case_code: str = Form(...),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not _has_project_access(user, project, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    clean_code = case_code.strip().lower().replace(" ", "-")

    existing = (
        db.query(models.Case)
        .filter(models.Case.project_id == project_id, models.Case.case_code == clean_code)
        .first()
    )
    if existing:
        # Başka merkezin vakasıysa kimin açtığını söyleme
        msg = f"Bu vaka kodu ({clean_code}) zaten kullanılıyor. Lütfen sonuna baş harflerinizi ekleyin."
        return RedirectResponse(
            url=f"/project/{project_id}/cases?error={quote(msg)}",
            status_code=303
        )

    new_case = models.Case(
        project_id=project_id,
        case_code=clean_code,
        created_by=user.id,
        center=user.center,
        is_locked=False
    )
    db.add(new_case)
    db.commit()
    db.refresh(new_case)

    return RedirectResponse(url=f"/project/{project_id}/cases/{new_case.id}", status_code=303)


def _render_case_form(
    request: Request,
    db: Session,
    user: models.User,
    project: models.Project,
    case: models.Case,
    section_id: Optional[int],
    saved: bool = False,
    submitted: Optional[dict] = None,
    errors: Optional[List[str]] = None,
):
    can_edit = (user.role == "admin" or case.created_by == user.id)

    # Mevcut değerleri sözlüğe al (hata sonrası tekrar gösterimde kullanıcının yazdıkları korunur)
    values_map = {cv.variable_id: (cv.value or "") for cv in case.values}

    sections_nav = []
    total_vars = 0
    total_filled = 0

    for sec in project.sections:
        sec_total = len(sec.variables)
        sec_filled = sum(1 for v in sec.variables if values_map.get(v.id, "").strip() != "")
        total_vars += sec_total
        total_filled += sec_filled
        sections_nav.append({
            "section": sec,
            "filled": sec_filled,
            "total": sec_total
        })
        for v in sec.variables:
            v.parsed_choices = json.loads(v.choices_json) if v.choices_json else None

    if submitted:
        values_map.update(submitted)

    active_section = None
    next_section_id = None
    if project.sections:
        if section_id:
            active_section = next((s for s in project.sections if s.id == section_id), project.sections[0])
        else:
            active_section = project.sections[0]

        idx = next((i for i, s in enumerate(project.sections) if s.id == active_section.id), 0)
        if idx + 1 < len(project.sections):
            next_section_id = project.sections[idx + 1].id

    creator = db.query(models.User).filter(models.User.id == case.created_by).first()
    creator_name = creator.full_name if creator else "Bilinmiyor"

    return templates.TemplateResponse(
        "case_form.html",
        {
            "request": request,
            "user": user,
            "project": project,
            "case": case,
            "creator_name": creator_name,
            "can_edit": can_edit,
            "sections_nav": sections_nav,
            "active_section": active_section,
            "next_section_id": next_section_id,
            "values_map": values_map,
            "total_vars": total_vars,
            "total_filled": total_filled,
            "saved": saved,
            "errors": errors or [],
        },
        status_code=422 if errors else 200,
    )


def _validate_value(var: models.Variable, value: str, range_confirmed: bool):
    """(kaydedilecek değer, hata mesajı) döner."""
    if value == "":
        return "", None

    if var.var_type == "numeric":
        normalized = value.replace(",", ".")
        try:
            number = float(normalized)
        except ValueError:
            return value, f"{var.label}: sayısal bir değer girin."
        if not math.isfinite(number):
            return value, f"{var.label}: sayısal bir değer girin."
        out_of_range = (var.min_val is not None and number < var.min_val) or \
                       (var.max_val is not None and number > var.max_val)
        if out_of_range and not range_confirmed:
            return value, f"{var.label}: değer beklenen aralığın dışında. Kontrol edip onay kutusunu işaretleyin."
        return normalized, None

    if var.var_type == "single_choice":
        options = json.loads(var.choices_json).get("options", []) if var.choices_json else []
        if value not in {str(o["code"]) for o in options}:
            return value, f"{var.label}: geçersiz seçenek."
        return value, None

    if var.var_type == "date":
        try:
            if len(value) != 10:
                raise ValueError
            date.fromisoformat(value)
        except ValueError:
            return value, f"{var.label}: geçerli bir tarih girin."
        return value, None

    return value, None


@app.get("/project/{project_id}/cases/{case_id}", response_class=HTMLResponse)
def view_case_form(
    project_id: int,
    case_id: int,
    request: Request,
    section_id: Optional[int] = None,
    saved: Optional[int] = None,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not _has_project_access(user, project, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    case = _visible_cases(user, project, db).filter(models.Case.id == case_id).first()
    if not case:
        return RedirectResponse(url=f"/project/{project_id}/cases", status_code=303)

    return _render_case_form(request, db, user, project, case, section_id, saved=(saved == 1))


@app.post("/project/{project_id}/cases/{case_id}/save")
async def save_case_section(
    project_id: int,
    case_id: int,
    request: Request,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not _has_project_access(user, project, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    case = _visible_cases(user, project, db).filter(models.Case.id == case_id).first()
    if not case:
        return RedirectResponse(url=f"/project/{project_id}/cases", status_code=303)

    can_edit = (user.role == "admin" or case.created_by == user.id)
    if not can_edit or case.is_locked:
        return RedirectResponse(url=f"/project/{project_id}/cases/{case_id}", status_code=303)

    form_data = await request.form()
    next_action = form_data.get("next_action", "stay")
    try:
        section_id = int(form_data.get("section_id"))
    except (TypeError, ValueError):
        return RedirectResponse(url=f"/project/{project_id}/cases/{case_id}", status_code=303)

    section = next((s for s in project.sections if s.id == section_id), None)
    if not section:
        return RedirectResponse(url=f"/project/{project_id}/cases/{case_id}", status_code=303)

    # Varsayılan visit kaydını bul
    visit = db.query(models.Visit).filter(models.Visit.project_id == project_id).order_by(models.Visit.order_index).first()
    visit_id = visit.id if visit else None

    existing = {cv.variable_id: cv for cv in case.values}
    submitted = {}
    to_save = {}
    errors = []

    # Önce tüm alanları doğrula; tek bir hata bile varsa hiçbir şey kaydedilmez
    for v in section.variables:
        raw_val = form_data.get(f"var_{v.id}")
        clean_val = str(raw_val).strip() if raw_val is not None else ""
        submitted[v.id] = clean_val

        stored = (existing[v.id].value or "") if v.id in existing else ""
        if clean_val == stored:
            continue

        value, error = _validate_value(v, clean_val, range_confirmed=form_data.get(f"ack_{v.id}") == "1")
        if error:
            errors.append(error)
        else:
            to_save[v.id] = value

    if errors:
        return _render_case_form(request, db, user, project, case, section_id, submitted=submitted, errors=errors)

    for var_id, value in to_save.items():
        if var_id in existing:
            existing[var_id].value = value or None
        elif value != "":
            db.add(models.CaseValue(case_id=case.id, visit_id=visit_id, variable_id=var_id, value=value))
    db.commit()

    # Sonraki bölüme mi geçilecek yoksa aynı bölümde mi kalınacak?
    target_section_id = section_id
    if next_action == "next":
        idx = next((i for i, s in enumerate(project.sections) if s.id == section_id), None)
        if idx is not None and idx + 1 < len(project.sections):
            target_section_id = project.sections[idx + 1].id

    return RedirectResponse(
        url=f"/project/{project_id}/cases/{case_id}?section_id={target_section_id}&saved=1",
        status_code=303
    )


@app.post("/project/{project_id}/cases/{case_id}/toggle-lock")
def toggle_case_lock(
    project_id: int,
    case_id: int,
    request: Request,
    current_section_id: Optional[str] = Form(None),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    # Kilitleme ve kilit açma yalnızca admin yetkisindedir
    if user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)

    case = db.query(models.Case).filter(models.Case.id == case_id, models.Case.project_id == project_id).first()
    if case:
        case.is_locked = not case.is_locked
        db.commit()

    sec_param = f"?section_id={int(current_section_id)}" if current_section_id and current_section_id.isdigit() else ""
    return RedirectResponse(url=f"/project/{project_id}/cases/{case_id}{sec_param}", status_code=303)

# ==============================================================================
# 7. R / CSV / DATA DICTIONARY (.ZIP) DIŞA AKTARMA (SADECE ADMIN + KİLİTLİ KAYITLAR)
# ==============================================================================

def _escape_r_string(text: str) -> str:
    return str(text).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ").replace("\r", " ")


@app.post("/project/{project_id}/export")
def export_project_zip(
    project_id: int,
    request: Request,
    export_mode: str = Form("selected"),
    case_ids: List[int] = Form(default=[]),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project:
        return RedirectResponse(url="/dashboard", status_code=303)

    # Güvenlik: Yalnızca kilitli (is_locked == True) kayıtlar dışa aktarılabilir
    query = db.query(models.Case).filter(
        models.Case.project_id == project_id,
        models.Case.is_locked == True
    )
    if export_mode == "selected":
        if not case_ids:
            return RedirectResponse(
                url=f"/project/{project_id}/cases?error=Indirmek+icin+en+az+bir+kilitli+vaka+secmelisiniz.",
                status_code=303
            )
        query = query.filter(models.Case.id.in_(case_ids))

    cases = query.order_by(models.Case.id.asc()).all()
    if not cases:
        return RedirectResponse(
            url=f"/project/{project_id}/cases?error=Disa+aktarilacak+kilitli+vaka+bulunamadi.",
            status_code=303
        )

    users_map = {u.id: u.full_name for u in db.query(models.User).all()}

    # Değişkenleri bölüm ve sıra düzeninde topla
    ordered_vars = []
    choices_lookup = {}  # var_id -> {"0": "Yok", "1": "Var"}

    for sec in project.sections:
        for v in sec.variables:
            parsed_choices = json.loads(v.choices_json) if v.choices_json else None
            ordered_vars.append((sec.title, v, parsed_choices))
            if parsed_choices and "options" in parsed_choices:
                choices_lookup[v.id] = {str(opt["code"]): opt["label"] for opt in parsed_choices["options"]}

    meta_headers = ["record_id", "case_code", "entered_by", "created_at"]
    var_headers = [v.var_name for _, v, _ in ordered_vars]
    all_headers = meta_headers + var_headers

    # 1. dataset_raw.csv (Ham sayısal kodlar)
    raw_buf = io.StringIO()
    raw_writer = csv.writer(raw_buf)
    raw_writer.writerow(all_headers)

    # 2. dataset_labeled.csv (Etiketli metin karşılıkları)
    lbl_buf = io.StringIO()
    lbl_writer = csv.writer(lbl_buf)
    lbl_writer.writerow(all_headers)

    for c in cases:
        val_map = {cv.variable_id: (cv.value or "") for cv in c.values}
        created_str = c.created_at.strftime("%Y-%m-%d %H:%M") if c.created_at else ""
        base_row = [c.id, c.case_code, users_map.get(c.created_by, ""), created_str]

        raw_row = list(base_row)
        lbl_row = list(base_row)

        for _, v, _ in ordered_vars:
            val = val_map.get(v.id, "").strip()
            if val == "":
                raw_row.append("NA")
                lbl_row.append("NA")
            else:
                raw_row.append(val)
                if v.var_type == "single_choice" and v.id in choices_lookup:
                    lbl_row.append(choices_lookup[v.id].get(val, val))
                else:
                    lbl_row.append(val)

        raw_writer.writerow(raw_row)
        lbl_writer.writerow(lbl_row)

    # 3. data_dictionary.csv
    dict_buf = io.StringIO()
    dict_writer = csv.writer(dict_buf)
    dict_writer.writerow(["var_name", "section", "label", "var_type", "unit", "min_val", "max_val", "choices"])

    for sec_title, v, parsed_choices in ordered_vars:
        choices_str = ""
        if parsed_choices and "options" in parsed_choices:
            choices_str = " | ".join([f"{opt['code']}={opt['label']}" for opt in parsed_choices["options"]])
        dict_writer.writerow([
            v.var_name,
            sec_title,
            v.label,
            v.var_type,
            v.unit or "",
            v.min_val if v.min_val is not None else "",
            v.max_val if v.max_val is not None else "",
            choices_str
        ])

    # 4. load_data.R (RStudio için otomatik factor, tarih ve etiket betiği)
    r_lines = [
        "# ============================================================================",
        f"# BKLabs Clinical EDC - Otomatik R Veri Hazirlama Betigi",
        f"# Proje: {_escape_r_string(project.title)}",
        f"# Olusturulma Tarihi: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"# Disa Aktarilan Kilitli Vaka Sayisi: {len(cases)}",
        "# ============================================================================",
        "",
        '# Calisma dizinini bu dosyanin bulundugu klasore ayarlayin (RStudio):',
        '# setwd(dirname(rstudioapi::getActiveDocumentContext()$path))',
        "",
        'df <- read.csv("dataset_raw.csv", stringsAsFactors = FALSE, na.strings = c("", "NA"))',
        "",
        "# 1. Tek Secimli (Kategorik) Degiskenlerin Factor Donusumu",
    ]

    for _, v, parsed_choices in ordered_vars:
        if v.var_type == "single_choice" and parsed_choices and parsed_choices.get("options"):
            opts = parsed_choices["options"]
            levels_str = ", ".join([str(opt["code"]) for opt in opts])
            labels_str = ", ".join([f'"{_escape_r_string(opt["label"])}"' for opt in opts])
            r_lines.append(
                f"df${v.var_name} <- factor(df${v.var_name}, levels = c({levels_str}), labels = c({labels_str}))"
            )

    r_lines.append("")
    r_lines.append("# 2. Tarih Degiskenlerinin Date Donusumu")
    for _, v, _ in ordered_vars:
        if v.var_type == "date":
            r_lines.append(f'df${v.var_name} <- as.Date(df${v.var_name}, format = "%Y-%m-%d")')

    r_lines.append("")
    r_lines.append("# 3. Degisken Etiketlerinin Atanmasi (rms, Hmisc ve gtsummary uyumlu)")
    for _, v, _ in ordered_vars:
        full_label = f"{v.label} ({v.unit})" if v.unit else v.label
        r_lines.append(f'attr(df${v.var_name}, "label") <- "{_escape_r_string(full_label)}"')

    r_lines.extend([
        "",
        "# Kontrol Ozeti",
        "str(df)",
        'message("BKLabs veri seti basariyla yuklendi: ", nrow(df), " vaka, ", ncol(df), " sutun.")',
        ""
    ])

    # Tüm dosyaları bellekte .zip paketine yaz
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("dataset_raw.csv", raw_buf.getvalue().encode("utf-8-sig"))
        zf.writestr("dataset_labeled.csv", lbl_buf.getvalue().encode("utf-8-sig"))
        zf.writestr("data_dictionary.csv", dict_buf.getvalue().encode("utf-8-sig"))
        zf.writestr("load_data.R", "\n".join(r_lines).encode("utf-8"))

    zip_buffer.seek(0)
    safe_proj_name = "".join([ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in project.title.lower()]).strip("_")
    filename = f"bklabs_{safe_proj_name or 'export'}_{datetime.now().strftime('%Y%m%d_%H%M')}.zip"

    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )

# ==============================================================================
# 8. KEŞİFÇİ VERİ ANALİZİ VE İSTATİSTİK MOTORU (ADMIN + ARAŞTIRMACILAR)
# ==============================================================================

def _parse_choice_map(var):
    """Variable.choices_json alanından {kod_str: etiket} sözlüğü döner."""
    mapping = {}
    if getattr(var, "choices_json", None):
        try:
            parsed = json.loads(var.choices_json)
            for opt in parsed.get("options", []):
                mapping[str(opt.get("code"))] = opt.get("label", str(opt.get("code")))
        except (ValueError, TypeError):
            pass
    return mapping


@app.get("/project/{project_id}/analysis", response_class=HTMLResponse)
def project_analysis_page(project_id: int, request: Request, db: Session = Depends(database.get_db)):
    user = auth.get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not _has_project_access(user, project, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    numeric_vars = []
    choice_vars = []
    all_vars_list = []

    for sec in project.sections:
        for v in sec.variables:
            item = {
                "id": v.id,
                "label": v.label,
                "var_name": v.var_name,
                "section": sec.title,
                "unit": v.unit or "",
                "var_type": v.var_type,
            }
            if v.var_type == "numeric":
                numeric_vars.append(item)
                all_vars_list.append(item)
            elif v.var_type == "single_choice":
                choice_vars.append(item)
                all_vars_list.append(item)

    return templates.TemplateResponse(
        "analysis.html",
        {
            "request": request,
            "user": user,
            "project": project,
            "numeric_vars": numeric_vars,
            "choice_vars": choice_vars,
            "all_vars": all_vars_list,
            "total_cases": _visible_cases(user, project, db).count(),
        },
    )


@app.get("/project/{project_id}/analysis/data")
def project_analysis_data(
    project_id: int,
    request: Request,
    mode: str = Query("univariate"),
    locked_only: bool = Query(False),
    exclude_missing: bool = Query(False),
    var_id: Optional[int] = Query(None),
    group_var_id: Optional[int] = Query(None),
    target_var_id: Optional[int] = Query(None),
    corr_var_ids: str = Query(""),
    db: Session = Depends(database.get_db),
):
    user = auth.get_current_user(request, db)
    if not user:
        return JSONResponse({"error": "Oturum gerekli"}, status_code=401)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project or not _has_project_access(user, project, db):
        return JSONResponse({"error": "Proje bulunamadı veya erişim izniniz yok"}, status_code=404)

    cases = [c for c in _visible_cases(user, project, db).all() if (not locked_only or c.is_locked)]
    all_vars = {v.id: v for sec in project.sections for v in sec.variables}

    # Projeyi pandas DataFrame'e dönüştür (kolon adları: v_{id})
    records = []
    for c in cases:
        row = {"_case_id": c.id, "_case_code": c.case_code}
        cv_map = {cv.variable_id: cv.value for cv in c.values}
        for vid, v in all_vars.items():
            raw = cv_map.get(vid, None)
            if v.var_type == "single_choice" and raw is not None and str(raw).strip() != "":
                cmap = _parse_choice_map(v)
                row[f"v_{vid}"] = cmap.get(str(raw), str(raw))
            else:
                row[f"v_{vid}"] = raw
        records.append(row)

    df = pd.DataFrame(records) if records else pd.DataFrame(columns=[f"v_{vid}" for vid in all_vars])

    if mode == "univariate":
        v = all_vars.get(var_id)
        if not v:
            return JSONResponse({"error": "Lütfen analiz edilecek bir değişken seçin."}, status_code=400)
        col = f"v_{v.id}"
        if col not in df.columns:
            df[col] = pd.Series(dtype="object")

        if v.var_type == "numeric":
            res = stats_engine.analyze_univariate_numeric(df[col], v.label, v.unit or "")
        else:
            res = stats_engine.analyze_univariate_categorical(df[col], v.label, exclude_missing=exclude_missing)
        res["total_cases"] = len(cases)
        return JSONResponse(res)

    elif mode == "group":
        gv = all_vars.get(group_var_id)
        tv = all_vars.get(target_var_id)
        if not gv or not tv:
            return JSONResponse({"error": "Grup ve hedef değişken seçilmelidir."}, status_code=400)
        g_col, t_col = f"v_{gv.id}", f"v_{tv.id}"
        if g_col not in df.columns or t_col not in df.columns:
            return JSONResponse({"error": "Seçilen değişkenlerde veri bulunamadı."}, status_code=400)

        t_type = "numeric" if tv.var_type == "numeric" else "categorical"
        res = stats_engine.analyze_group_comparison(
            df=df,
            group_col=g_col,
            target_col=t_col,
            target_type=t_type,
            group_label=gv.label,
            target_label=tv.label,
            target_unit=tv.unit or "",
        )
        return JSONResponse(res)

    elif mode == "correlation":
        ids = [int(x.strip()) for x in corr_var_ids.split(",") if x.strip().isdigit()]
        col_meta = []
        for vid in ids:
            v = all_vars.get(vid)
            if v and v.var_type == "numeric" and f"v_{vid}" in df.columns:
                col_meta.append({"col": f"v_{vid}", "label": v.label})
        if len(col_meta) < 2:
            return JSONResponse({"error": "Korelasyon matrisi için en az 2 sayısal değişken seçin."}, status_code=400)

        res = stats_engine.analyze_correlation_matrix(df, col_meta)
        return JSONResponse(res)

    return JSONResponse({"error": "Geçersiz analiz modu."}, status_code=400)
