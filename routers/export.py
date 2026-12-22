"""R / CSV / veri sözlüğü (.zip) dışa aktarma (yalnızca yetkili yöneticiler, kilitli kayıtlar)."""
import csv
import io
import json
import zipfile
from datetime import datetime
from typing import List

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse, StreamingResponse
from sqlalchemy.orm import selectinload, Session

import auth
import database
import models
from permissions import admin_has_project

router = APIRouter()


def _csv_safe(value, numeric: bool = False) -> str:
    """Excel'de formül olarak çalışabilecek hücreleri (=, +, -, @ ile başlayanlar) etkisiz hale getirir."""
    text = "" if value is None else str(value)
    if text and text[0] in "=+-@\t\r":
        if numeric:
            try:
                float(text)
                return text  # gerçek negatif sayılar bozulmasın
            except ValueError:
                pass
        return "'" + text
    return text


def _escape_r_string(text: str) -> str:
    return str(text).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ").replace("\r", " ")


@router.post("/project/{project_id}/export")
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
    if not admin_has_project(user, project_id, db):
        return RedirectResponse(url="/dashboard", status_code=303)

    project = db.query(models.Project).filter(models.Project.id == project_id).first()
    if not project:
        return RedirectResponse(url="/dashboard", status_code=303)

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

    cases = query.options(selectinload(models.Case.values)).order_by(models.Case.id.asc()).all()
    if not cases:
        return RedirectResponse(
            url=f"/project/{project_id}/cases?error=Disa+aktarilacak+kilitli+vaka+bulunamadi.",
            status_code=303
        )

    users_map = {u.id: u.full_name for u in db.query(models.User).all()}

    ordered_vars = []
    choices_lookup = {}

    for sec in project.sections:
        for v in sec.variables:
            parsed_choices = json.loads(v.choices_json) if v.choices_json else None
            ordered_vars.append((sec.title, v, parsed_choices))
            if parsed_choices and "options" in parsed_choices:
                choices_lookup[v.id] = {str(opt["code"]): opt["label"] for opt in parsed_choices["options"]}

    meta_headers = ["record_id", "case_code", "entered_by", "created_at"]
    var_headers = [v.var_name for _, v, _ in ordered_vars]
    all_headers = meta_headers + var_headers

    raw_buf = io.StringIO()
    raw_writer = csv.writer(raw_buf)
    raw_writer.writerow(all_headers)

    lbl_buf = io.StringIO()
    lbl_writer = csv.writer(lbl_buf)
    lbl_writer.writerow(all_headers)

    for c in cases:
        val_map = {cv.variable_id: (cv.value or "") for cv in c.values}
        created_str = c.created_at.strftime("%Y-%m-%d %H:%M") if c.created_at else ""
        base_row = [c.id, _csv_safe(c.case_code), _csv_safe(users_map.get(c.created_by, "")), created_str]

        raw_row = list(base_row)
        lbl_row = list(base_row)

        for _, v, _ in ordered_vars:
            val = val_map.get(v.id, "").strip()
            if val == "":
                raw_row.append("NA")
                lbl_row.append("NA")
            else:
                safe_val = _csv_safe(val, numeric=(v.var_type == "numeric"))
                raw_row.append(safe_val)
                if v.var_type == "single_choice" and v.id in choices_lookup:
                    lbl_row.append(_csv_safe(choices_lookup[v.id].get(val, val)))
                else:
                    lbl_row.append(safe_val)

        raw_writer.writerow(raw_row)
        lbl_writer.writerow(lbl_row)

    dict_buf = io.StringIO()
    dict_writer = csv.writer(dict_buf)
    dict_writer.writerow(["var_name", "section", "label", "var_type", "unit", "min_val", "max_val", "choices"])

    for sec_title, v, parsed_choices in ordered_vars:
        choices_str = ""
        if parsed_choices and "options" in parsed_choices:
            choices_str = " | ".join([f"{opt['code']}={opt['label']}" for opt in parsed_choices["options"]])
        dict_writer.writerow([
            v.var_name,
            _csv_safe(sec_title),
            _csv_safe(v.label),
            v.var_type,
            _csv_safe(v.unit or ""),
            v.min_val if v.min_val is not None else "",
            v.max_val if v.max_val is not None else "",
            _csv_safe(choices_str)
        ])

    r_lines = [
        "# ============================================================================",
        "# BKLabs Clinical EDC - Otomatik R Veri Hazirlama Betigi",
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
