"""Form tasarımı: bölümler ve değişkenler (yalnızca yetkili yöneticiler)."""
import json
import math
import re
from typing import List, Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

import audit
import auth
import database
import models
from permissions import admin_has_project
from web import templates

router = APIRouter()

VAR_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
RESERVED_VAR_NAMES = {"record_id", "case_code", "entered_by", "created_at"}  # export meta sütunları
VAR_TYPES = {"numeric", "single_choice", "date", "text"}


class FormError(Exception):
    """Kullanıcıya gösterilecek form doğrulama hatası."""


def _parse_number(raw: Optional[str], label: str) -> Optional[float]:
    text = (raw or "").strip().replace(",", ".")
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        raise FormError(f"{label} sayısal olmalıdır.")
    if not math.isfinite(number):
        raise FormError(f"{label} sayısal olmalıdır.")
    return number


def _parse_variable_form(label, var_name, var_type, unit, min_val, max_val, display_style, codes, labels) -> dict:
    """Değişken formunu doğrular; hata varsa FormError fırlatır."""
    clean_label = " ".join((label or "").split())
    if not clean_label:
        raise FormError("Form etiketi boş olamaz.")

    name = (var_name or "").strip().lower()
    if not VAR_NAME_RE.match(name):
        raise FormError(
            "Değişken kodu küçük harfle başlamalı ve yalnızca İngilizce harf, rakam ve alt çizgi içermelidir (en çok 64 karakter)."
        )
    if name in RESERVED_VAR_NAMES:
        raise FormError(f"'{name}' kodu dışa aktarımda kullanılan ayrılmış bir addır; başka bir kod seçin.")
    if var_type not in VAR_TYPES:
        raise FormError("Geçersiz değişken tipi.")

    parsed_min = parsed_max = None
    clean_unit = None
    if var_type == "numeric":
        parsed_min = _parse_number(min_val, "Min uyarı sınırı")
        parsed_max = _parse_number(max_val, "Max uyarı sınırı")
        if parsed_min is not None and parsed_max is not None and parsed_min > parsed_max:
            raise FormError("Min uyarı sınırı, max sınırından büyük olamaz.")
        clean_unit = (unit or "").strip() or None

    choices_json = None
    if var_type == "single_choice":
        style = display_style if display_style in ("radio", "dropdown") else "radio"
        options, seen = [], set()
        for code, option_label in zip(codes, labels):
            code = str(code).strip()
            option_label = " ".join(option_label.split())
            if option_label == "":
                continue  # etiketi boş satırlar yok sayılır
            if code == "":
                raise FormError("Her seçenek için bir kod girin.")
            try:
                code_int = int(code)
            except ValueError:
                raise FormError(f"Seçenek kodu tam sayı olmalıdır: '{code}'.")
            if code_int in seen:
                raise FormError(f"Seçenek kodu birden fazla kullanılmış: {code_int}.")
            seen.add(code_int)
            options.append({"code": code_int, "label": option_label})
        if len(options) < 2:
            raise FormError("Tek seçimli değişken için en az 2 seçenek (kod ve etiket) tanımlayın.")
        choices_json = json.dumps({"style": style, "options": options}, ensure_ascii=False)

    return {
        "label": clean_label, "var_name": name, "var_type": var_type, "unit": clean_unit,
        "min_val": parsed_min, "max_val": parsed_max, "choices_json": choices_json,
    }


def _used_values(var_id: int, db: Session) -> set:
    rows = (
        db.query(models.CaseValue.value)
        .filter(models.CaseValue.variable_id == var_id, models.CaseValue.value.isnot(None), models.CaseValue.value != "")
        .distinct().all()
    )
    return {r[0] for r in rows}


@router.get("/project/{project_id}/builder", response_class=HTMLResponse)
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
    if not admin_has_project(user, project_id, db):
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


@router.post("/project/{project_id}/sections/create")
def create_section(
    project_id: int,
    request: Request,
    title: str = Form(...),
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    if not admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    max_order = db.query(models.Section).filter(models.Section.project_id == project_id).count()
    new_sec = models.Section(project_id=project_id, title=title.strip(), order_index=max_order + 1)
    db.add(new_sec)
    db.commit()
    db.refresh(new_sec)

    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={new_sec.id}", status_code=303)


@router.post("/project/{project_id}/sections/{section_id}/move")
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
    if not admin_has_project(user, project_id, db):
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


def _remove_variable(var: models.Variable, db: Session, user=None, project_id: Optional[int] = None):
    if _variable_has_data(var.id, db):
        var.is_archived = True
        if user is not None:
            audit.record(db, user, project_id, "variable_archived", var=var, detail="Verisi olduğu için arşivlendi")
    else:
        if user is not None:
            audit.record(db, user, project_id, "variable_deleted", var=var)
        db.query(models.CaseValue).filter(models.CaseValue.variable_id == var.id).delete()
        db.delete(var)


@router.post("/project/{project_id}/sections/{section_id}/delete")
def delete_section(
    project_id: int,
    section_id: int,
    request: Request,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    if not admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    sec = db.query(models.Section).filter(models.Section.id == section_id, models.Section.project_id == project_id).first()
    if sec:
        sec_title = sec.title
        for var in db.query(models.Variable).filter(models.Variable.section_id == sec.id).all():
            _remove_variable(var, db, user, project_id)
        db.flush()
        remaining = db.query(models.Variable).filter(models.Variable.section_id == sec.id).count()
        if remaining:
            sec.is_archived = True
            audit.record(db, user, project_id, "section_archived", detail=f"Bölüm: {sec_title}")
        else:
            audit.record(db, user, project_id, "section_deleted", detail=f"Bölüm: {sec_title}")
            db.expire(sec, ["variables"])
            db.delete(sec)
        db.commit()

    return RedirectResponse(url=f"/project/{project_id}/builder", status_code=303)


@router.post("/project/{project_id}/sections/{section_id}/variables/create")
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
    if not admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    section = (
        db.query(models.Section)
        .filter(models.Section.id == section_id, models.Section.project_id == project_id, models.Section.is_archived == False)
        .first()
    )
    if not section:
        return RedirectResponse(url=f"/project/{project_id}/builder", status_code=303)

    def back(error: str):
        return RedirectResponse(
            url=f"/project/{project_id}/builder?section_id={section_id}&error={quote(error)}", status_code=303
        )

    try:
        data = _parse_variable_form(label, var_name, var_type, unit, min_val, max_val, display_style, choice_codes, choice_labels)
    except FormError as exc:
        return back(str(exc))

    existing = (
        db.query(models.Variable)
        .join(models.Section)
        .filter(
            models.Section.project_id == project_id,
            models.Section.is_archived == False,
            models.Variable.is_archived == False,
            models.Variable.var_name == data["var_name"],
        )
        .first()
    )
    if existing:
        return back(f"Bu değişken kodu ({data['var_name']}) projede zaten mevcut.")

    max_order = db.query(models.Variable).filter(models.Variable.section_id == section_id).count()
    db.add(models.Variable(section_id=section_id, order_index=max_order + 1, **data))
    db.commit()

    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={section_id}", status_code=303)


@router.post("/project/{project_id}/variables/{var_id}/edit")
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
    if not admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    var = (
        db.query(models.Variable)
        .join(models.Section)
        .filter(models.Variable.id == var_id, models.Section.project_id == project_id)
        .first()
    )
    if not var:
        return RedirectResponse(url=f"/project/{project_id}/builder", status_code=303)

    def back(error: str):
        return RedirectResponse(
            url=f"/project/{project_id}/builder?section_id={var.section_id}&error={quote(error)}", status_code=303
        )

    try:
        data = _parse_variable_form(label, var_name, var_type, unit, min_val, max_val, display_style, choice_codes, choice_labels)
    except FormError as exc:
        return back(str(exc))

    duplicate = (
        db.query(models.Variable)
        .join(models.Section)
        .filter(
            models.Section.project_id == project_id,
            models.Section.is_archived == False,
            models.Variable.is_archived == False,
            models.Variable.var_name == data["var_name"],
            models.Variable.id != var_id
        )
        .first()
    )
    if duplicate:
        return back(f"Bu değişken kodu ({data['var_name']}) başka bir değişkende kullanılıyor.")

    # Veri girilmiş değişkende tip değişikliği ve kullanılan seçenek kodlarının silinmesi engellenir
    used = _used_values(var.id, db)
    if used:
        if data["var_type"] != var.var_type:
            return back("Bu değişkende veri var; tipi değiştirilemez. Yeni bir değişken oluşturup eskisini arşivleyin.")
        if data["var_type"] == "single_choice":
            new_codes = {str(o["code"]) for o in json.loads(data["choices_json"])["options"]}
            missing = sorted(used - new_codes)
            if missing:
                return back(
                    "Bu seçenek kodlarıyla kayıtlı veri var, kaldırılamaz veya değiştirilemez: " + ", ".join(missing)
                )

    var.label = data["label"]
    var.var_name = data["var_name"]
    var.var_type = data["var_type"]
    var.unit = data["unit"]
    var.min_val = data["min_val"]
    var.max_val = data["max_val"]
    var.choices_json = data["choices_json"]

    db.commit()
    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={var.section_id}", status_code=303)


@router.post("/project/{project_id}/variables/{var_id}/move")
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
    if not admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    var = (
        db.query(models.Variable)
        .join(models.Section)
        .filter(models.Variable.id == var_id, models.Section.project_id == project_id)
        .first()
    )
    if not var:
        return RedirectResponse(url=f"/project/{project_id}/builder", status_code=303)

    variables = db.query(models.Variable).filter(models.Variable.section_id == var.section_id, models.Variable.is_archived == False).order_by(models.Variable.order_index).all()
    idx = next((i for i, item in enumerate(variables) if item.id == var_id), None)

    if idx is not None:
        if direction == "up" and idx > 0:
            variables[idx].order_index, variables[idx - 1].order_index = variables[idx - 1].order_index, variables[idx].order_index
        elif direction == "down" and idx < len(variables) - 1:
            variables[idx].order_index, variables[idx + 1].order_index = variables[idx + 1].order_index, variables[idx].order_index
        db.commit()

    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={var.section_id}", status_code=303)


@router.post("/project/{project_id}/variables/{var_id}/delete")
def delete_variable(
    project_id: int,
    var_id: int,
    request: Request,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    if not admin_has_project(user, project_id, db):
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
    _remove_variable(var, db, user, project_id)
    db.commit()

    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={sec_id}", status_code=303)


@router.post("/project/{project_id}/variables/{var_id}/restore")
def restore_variable(
    project_id: int,
    var_id: int,
    request: Request,
    db: Session = Depends(database.get_db)
):
    user = auth.get_current_user(request, db)
    if not user or user.role != "admin":
        return RedirectResponse(url="/dashboard", status_code=303)
    if not admin_has_project(user, project_id, db):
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
    audit.record(db, user, project_id, "variable_restored", var=var)
    db.commit()
    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={var.section_id}", status_code=303)
