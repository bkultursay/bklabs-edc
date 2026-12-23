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
import database
import models
import visit_service
from guards import current_user, managed_project
from web import templates

router = APIRouter()

VAR_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
RESERVED_VAR_NAMES = {"record_id", "case_code", "entered_by", "created_at", "visit_order", "visit_code", "visit_name"}  # export meta sütunları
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


def _parse_variable_form(label, var_name, var_type, unit, min_val, max_val, codes, labels) -> dict:
    """Değişken formunu doğrular; hata varsa FormError fırlatır."""
    clean_label = " ".join((label or "").split())
    if not clean_label:
        raise FormError("Sorunun adını yazın.")

    name = (var_name or "").strip().lower()
    if not VAR_NAME_RE.match(name):
        raise FormError(
            "Değişken adı küçük harfle başlamalı ve yalnızca İngilizce harf, rakam ve alt çizgi içermelidir (en çok 64 karakter)."
        )
    if name in RESERVED_VAR_NAMES:
        raise FormError(f"'{name}' kodu dışa aktarımda kullanılan ayrılmış bir addır; başka bir kod seçin.")
    if var_type not in VAR_TYPES:
        raise FormError("Geçersiz değişken tipi.")

    parsed_min = parsed_max = None
    clean_unit = None
    if var_type == "numeric":
        parsed_min = _parse_number(min_val, "En az sınırı")
        parsed_max = _parse_number(max_val, "En çok sınırı")
        if parsed_min is not None and parsed_max is not None and parsed_min > parsed_max:
            raise FormError("En az sınırı, en çok sınırından büyük olamaz.")
        clean_unit = (unit or "").strip() or None

    choices_json = None
    if var_type == "single_choice":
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
        choices_json = json.dumps({"options": options}, ensure_ascii=False)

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
    visit_id: Optional[int] = None,
    error: Optional[str] = None,
    user: models.User = Depends(current_user),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    active = next((s for s in project.sections if s.id == section_id), project.sections[0] if project.sections else None)
    plan = visit_service.schedule(db, project)
    filled_cells = visit_service.cells_with_data(db, project)
    used = {}
    if active:
        CV = models.CaseValue
        rows = db.query(CV.variable_id, CV.value).filter(
            CV.variable_id.in_([v.id for v in active.variables]), CV.value.isnot(None), CV.value != ""
        ).distinct()
        for var_id, value in rows:
            used.setdefault(var_id, set()).add(value)

    questions = []
    for v in active.variables if active else []:
        options = json.loads(v.choices_json).get("options", []) if v.choices_json else []
        questions.append({
            "id": v.id, "label": v.label, "code": v.var_name, "type": v.var_type, "unit": v.unit or "",
            "min": _number_text(v.min_val), "max": _number_text(v.max_val),
            # used: kayıtlı veride geçen seçenek; kodu değiştirilemez, seçenek kaldırılamaz
            "options": [{**o, "used": str(o["code"]) in used.get(v.id, ())} for o in options],
            "has_data": v.id in used,
            "visits": [vis.id for vis in project.visits if v.id in plan[vis.id]],
            "fixed_visits": [vis.id for vis in project.visits if (vis.id, v.id) in filled_cells],
        })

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
    names = {v.var_name: v.id for sec in project.sections for v in sec.variables}
    names.update({name: 0 for name in RESERVED_VAR_NAMES})
    return templates.TemplateResponse(
        "form_builder.html",
        {
            "request": request, "user": user, "project": project, "active": active, "questions": questions,
            "archived_vars": archived_vars, "error": error, "visit_names": {v.id: v.name for v in project.visits},
            "setup": {
                "project": project.id, "section": active.id if active else None, "questions": questions, "names": names,
                "baseline": visit_service.baseline(project).id,
            },
        },
    )


def _shift(items: list, index: Optional[int], step: int):
    """Bir öğeyi listede bir basamak kaydırır ve sırayı baştan numaralar (silinenlerden kalan boşluk veya eşitlik kalmaz)."""
    if index is None or not 0 <= index + step < len(items):
        return
    items = list(items)
    items[index], items[index + step] = items[index + step], items[index]
    for n, item in enumerate(items, start=1):
        item.order_index = n


def _number_text(value: Optional[float]) -> str:
    return "" if value is None else f"{value:.10g}".replace(".", ",")


def _picked_visits(project: models.Project, visit_ids: List[int]) -> List[models.Visit]:
    """Formdaki "Ne zaman sorulsun?" kutuları. Tek zaman noktalı çalışmada kutu yoktur."""
    if len(project.visits) == 1:
        return [project.visits[0]]
    picked = [v for v in project.visits if v.id in visit_ids]
    if len(picked) != len(set(visit_ids)):
        raise FormError("Seçilen zaman noktası bulunamadı. Sayfayı yenileyip tekrar deneyin.")
    if not picked:
        raise FormError("En az bir zaman noktası seçin.")
    return picked


@router.post("/project/{project_id}/sections/create")
def create_section(
    project_id: int,
    title: str = Form(...),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    max_order = db.query(models.Section).filter(models.Section.project_id == project_id).count()
    new_sec = models.Section(project_id=project_id, title=title.strip(), order_index=max_order + 1)
    db.add(new_sec)
    db.commit()
    db.refresh(new_sec)

    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={new_sec.id}", status_code=303)


@router.post("/project/{project_id}/sections/{section_id}/rename")
def rename_section(
    project_id: int,
    section_id: int,
    title: str = Form(...),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    section = next((s for s in project.sections if s.id == section_id), None)
    clean = " ".join(title.split())
    if section and clean:
        section.title = clean
        db.commit()
    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={section_id}", status_code=303)


@router.post("/project/{project_id}/sections/{section_id}/move")
def move_section(
    project_id: int,
    section_id: int,
    direction: str = Form(...),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    sections = list(project.sections)
    idx = next((i for i, s in enumerate(sections) if s.id == section_id), None)

    _shift(sections, idx, {"left": -1, "right": 1}.get(direction, 0))
    db.commit()

    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={section_id}", status_code=303)


def _get_variable(db: Session, project_id: int, var_id: int) -> Optional[models.Variable]:
    """Değişkeni yalnızca bu projeye aitse döner."""
    return (
        db.query(models.Variable)
        .join(models.Section)
        .filter(models.Variable.id == var_id, models.Section.project_id == project_id)
        .first()
    )


def _variable_has_data(var_id: int, db: Session) -> bool:
    return (
        db.query(models.CaseValue)
        .filter(
            models.CaseValue.variable_id == var_id,
            visit_service.has_entry(),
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
        db.query(models.VisitVariable).filter(models.VisitVariable.variable_id == var.id).delete()
        db.delete(var)


@router.post("/project/{project_id}/sections/{section_id}/delete")
def delete_section(
    project_id: int,
    section_id: int,
    user: models.User = Depends(current_user),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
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
    label: str = Form(...),
    var_name: str = Form(...),
    var_type: str = Form(...),
    unit: Optional[str] = Form(None),
    min_val: Optional[str] = Form(None),
    max_val: Optional[str] = Form(None),
    choice_codes: List[str] = Form(default=[]),
    choice_labels: List[str] = Form(default=[]),
    visit_ids: List[int] = Form(default=[]),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    section = (
        db.query(models.Section)
        .filter(models.Section.id == section_id, models.Section.project_id == project_id, models.Section.is_archived == False)
        .first()
    )
    if not section:
        return RedirectResponse(url=f"/project/{project_id}/builder", status_code=303)

    url = f"/project/{project_id}/builder?section_id={section_id}"

    def back(error: str):
        return RedirectResponse(url=f"{url}&error={quote(error)}", status_code=303)

    try:
        data = _parse_variable_form(label, var_name, var_type, unit, min_val, max_val, choice_codes, choice_labels)
        visits = _picked_visits(project, visit_ids)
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
        return back(f"Bu değişken adı ({data['var_name']}) çalışmada zaten kullanılıyor.")

    max_order = db.query(models.Variable).filter(models.Variable.section_id == section_id).count()
    var = models.Variable(section_id=section_id, order_index=max_order + 1, **data)
    db.add(var)
    db.flush()
    for visit in visits:
        db.add(models.VisitVariable(visit_id=visit.id, variable_id=var.id))
    db.commit()

    return RedirectResponse(url=url, status_code=303)


@router.post("/project/{project_id}/variables/{var_id}/edit")
def edit_variable(
    project_id: int,
    var_id: int,
    label: str = Form(...),
    var_name: str = Form(...),
    var_type: str = Form(...),
    unit: Optional[str] = Form(None),
    min_val: Optional[str] = Form(None),
    max_val: Optional[str] = Form(None),
    choice_codes: List[str] = Form(default=[]),
    choice_labels: List[str] = Form(default=[]),
    visit_ids: List[int] = Form(default=[]),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    var = _get_variable(db, project_id, var_id)
    if not var:
        return RedirectResponse(url=f"/project/{project_id}/builder", status_code=303)

    def back(error: str):
        return RedirectResponse(
            url=f"/project/{project_id}/builder?section_id={var.section_id}&error={quote(error)}", status_code=303
        )

    try:
        data = _parse_variable_form(label, var_name, var_type, unit, min_val, max_val, choice_codes, choice_labels)
        # Verisi olan zaman noktasının kutusu kapalı olduğu için formdan gelmez; işareti aşağıda zaten korunur
        fixed = [v for v, x in visit_service.cells_with_data(db, project) if x == var_id]
        visits = _picked_visits(project, visit_ids + fixed) if not var.is_archived else []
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
        return back(f"Bu değişken adı ({data['var_name']}) başka bir soruda kullanılıyor.")

    # Veri girilmiş değişkende tip değişikliği ve kullanılan seçenek kodlarının silinmesi engellenir
    used = _used_values(var.id, db)
    if used:
        if data["var_type"] != var.var_type:
            return back("Bu soruya veri girilmiş; yanıt türü değiştirilemez. Yeni bir soru ekleyip eskisini silin.")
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
    if visits:
        cells = {(v.id, var.id) for v in project.visits}
        visit_service.update_schedule(db, project, cells, {(v.id, var.id) for v in visits})

    db.commit()
    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={var.section_id}", status_code=303)


@router.post("/project/{project_id}/variables/{var_id}/move")
def move_variable(
    project_id: int,
    var_id: int,
    direction: str = Form(...),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    var = _get_variable(db, project_id, var_id)
    if not var:
        return RedirectResponse(url=f"/project/{project_id}/builder", status_code=303)

    variables = db.query(models.Variable).filter(models.Variable.section_id == var.section_id, models.Variable.is_archived == False).order_by(models.Variable.order_index).all()
    idx = next((i for i, item in enumerate(variables) if item.id == var_id), None)

    _shift(variables, idx, {"up": -1, "down": 1}.get(direction, 0))
    db.commit()

    return RedirectResponse(url=f"/project/{project_id}/builder?section_id={var.section_id}", status_code=303)


@router.post("/project/{project_id}/variables/{var_id}/delete")
def delete_variable(
    project_id: int,
    var_id: int,
    user: models.User = Depends(current_user),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    var = _get_variable(db, project_id, var_id)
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
    user: models.User = Depends(current_user),
    project: models.Project = Depends(managed_project),
    db: Session = Depends(database.get_db),
):
    var = _get_variable(db, project_id, var_id)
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
