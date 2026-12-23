"""Kendi verim: kullanıcının tarayıcıda hazırladığı dosyanın analizi.

Dosya sunucuya gelmez. Tarayıcı, her istekle yalnızca o analizde kullanılan sütunları gönderir; istek bitince bellekten
silinir. Buradaki hiçbir şey veritabanına veya günlüğe yazılmaz. Hesap ve tablolar çalışma verisiyle aynı koddur
(analysis_request.py); yalnızca verinin geldiği yer farklıdır (OwnStudy).
"""
import math
import re
from datetime import date
from types import SimpleNamespace
from typing import List

import visit_service
from analysis_data import AnalysisError, Study
from analysis_text import Words
from export_service import _r_str

MAX_BODY = 9 * 1024 * 1024
MAX_ROWS, MAX_COLUMNS, MAX_OPTIONS, MAX_CELL = 10_000, 125, 40, 40
SAMPLE_FILE, SAMPLE_ROWS = "bklabs-ornek.xlsx", 186          # demo ziyaretçisi yalnızca bununla dener (uret_ornek_excel.py)
TYPES = ("numeric", "single_choice", "date")
ONLY = SimpleNamespace(id=1, name="")                        # dosyada zaman noktası yoktur: her sütun ayrı değişken
BROKEN = "Dosyanın verisi okunamadı. Hazırlığa dönüp yeniden deneyin."


def _text(value, limit: int) -> str:
    return " ".join(str(value if value is not None else "").split())[:limit]


def _raw(value) -> str:
    """Dosyadaki yazımıyla metin (R kodu bununla eşleştirir)."""
    return str(value if value is not None else "")[:300]


class OwnFile:
    """İstekle gelen dosya bilgisi ve sütunlar. Tarayıcıya güvenilmez: tür, uzunluk ve sayı biçimi yeniden denetlenir."""

    def __init__(self, data):
        if not isinstance(data, dict) or not isinstance(data.get("columns"), list) or not isinstance(data.get("rows"), int):
            raise AnalysisError(BROKEN)
        self.rows = data["rows"]
        if not 0 < self.rows <= MAX_ROWS or not 0 < len(data["columns"]) <= MAX_COLUMNS:
            raise AnalysisError(f"En çok {MAX_ROWS:,} satır ve bir analizde {MAX_COLUMNS} sütun kullanılabilir.".replace(",", ".", 1))
        self.name = _text(data.get("name"), 120) or "dosya"
        self.kind = data.get("kind") if data.get("kind") in ("xlsx", "csv", "sav") else "xlsx"
        self.sheet = _raw(data.get("sheet"))
        self.header = data["header"] if isinstance(data.get("header"), int) and 0 < data["header"] < 100_000 else 1
        self.sep = data.get("sep") if data.get("sep") in (";", ",", "\t", "|") else ";"
        self.encoding = data.get("encoding") if data.get("encoding") in ("UTF-8", "UTF-8-BOM", "windows-1254", "UTF-16LE", "UTF-16BE") else "UTF-8"
        self.from1904 = bool(data.get("epoch1904"))
        self.columns = [self._column(c) for c in data["columns"]]
        if len({c.id for c in self.columns}) != len(self.columns):
            raise AnalysisError(BROKEN)

    def _column(self, c) -> SimpleNamespace:
        if not isinstance(c, dict) or not isinstance(c.get("id"), int) or not 0 < c["id"] < 10_000 or c.get("type") not in TYPES:
            raise AnalysisError(BROKEN)
        values = c.get("values")
        if not isinstance(values, list) or len(values) != self.rows:
            raise AnalysisError(BROKEN)
        options = []
        if c["type"] == "single_choice":
            given = c.get("options")
            if not isinstance(given, list) or not 0 < len(given) <= MAX_OPTIONS or not all(isinstance(o, dict) for o in given):
                raise AnalysisError(BROKEN)
            options = [{"code": _text(o.get("code"), 10), "label": _text(o.get("label"), 120) or "?",
                        "raws": [_raw(r) for r in (o.get("raws") if isinstance(o.get("raws"), list) else [])][:200]} for o in given]
        check = {"numeric": _is_number, "date": _is_date}.get(c["type"]) or {o["code"] for o in options}.__contains__
        for v in set(v if isinstance(v, str) else _not_text(v) for v in values):
            if v is not None and (len(v) > MAX_CELL or not check(v)):
                raise AnalysisError(BROKEN)
        missing = c.get("missing") if isinstance(c.get("missing"), list) else []
        return SimpleNamespace(
            id=c["id"], var_type=c["type"], label=_text(c.get("label"), 120) or "Sütun", unit=_text(c.get("unit"), 20), options=options, ordered=bool(c.get("ordered")),
            src=_raw(c.get("name")), missing=[_raw(m) for m in missing[:200]], big=c.get("big") if c.get("big") in (".", ",") else "",
            order="mdy" if c.get("order") == "mdy" else "dmy", raw=values)


def _not_text(value):
    if value is not None:
        raise AnalysisError(BROKEN)


def _is_number(text: str) -> bool:
    try:
        return math.isfinite(float(text)) and "_" not in text
    except ValueError:
        return False


def _is_date(text: str) -> bool:
    try:
        return len(text) == 10 and bool(date.fromisoformat(text))
    except ValueError:
        return False


class OwnStudy(Study):
    """Study'nin aynısı; değişkenler ve değerler veritabanından değil OwnFile'dan gelir. Bütün satırlar kullanılabilir."""

    def __init__(self, file: OwnFile, w: Words, derived=None):
        self.file = file
        self._start(w, {ONLY.id: {c.id for c in file.columns}}, {c.id: c for c in file.columns}, {ONLY.id: ONLY}, derived)

    def read(self, picks) -> int:
        for p in picks:
            p.locked, p.raw = [True] * self.file.rows, p.var.raw
        return self.file.rows

    # ---- R kodu ----

    def r_names(self) -> dict:
        names, taken = {}, {"ham", "df", "d", "fit", "dd"}
        for c in self.file.columns:
            base = visit_service.suggest_code(c.label) or "sutun"
            base = f"x_{base}" if base[0].isdigit() else base
            name, n = base, 2
            while name in taken:
                name, n = f"{base}_{n}", n + 1
            taken.add(name)
            names[(c.id, ONLY.id)] = name
        return names

    def r_head(self) -> List[str]:
        """Kullanıcının kendi dosyasını okuyup ekrandaki hazırlığın aynısını uygulayan satırlar."""
        f, names = self.file, self.r_names()
        types = {c.var_type for c in f.columns}
        out = [f"# Veri: {_r_str(f.name)}. Bu dosyayı ve R kodunu aynı klasöre koyup çalıştırın.",
               '# Eksik paket varsa: install.packages("paket_adi")', ""]
        path = f'"{_r_str(f.name)}"'
        if f.kind == "xlsx":
            out += [f'ham <- readxl::read_excel({path}, sheet = "{_r_str(f.sheet)}", skip = {f.header - 1}, col_types = "text", .name_repair = "minimal")']
        elif f.kind == "csv":
            sep = "\\t" if f.sep == "\t" else f.sep
            out += [f'ham <- read.csv({path}, sep = "{sep}", skip = {f.header - 1}, colClasses = "character", check.names = FALSE, na.strings = "", fileEncoding = "{f.encoding}")']
        else:
            out += [f"ham <- haven::read_sav({path})", "ham[] <- lapply(ham, function(x) as.character(haven::zap_labels(x)))"]
        out += ["", "# Hazırlık: sitede yaptığınız seçimler", 'temiz <- function(x, eksik = character()) { x <- trimws(gsub("\\u00a0", " ", as.character(x))); x[x %in% c("", eksik)] <- NA; x }']
        if "numeric" in types:
            out += ['sayi <- function(x, eksik = character(), binlik = "") {', "  x <- temiz(x, eksik)",
                    '  if (nzchar(binlik)) { b <- grepl(paste0("^[-+]?[0-9]{1,3}([", binlik, "][0-9]{3})+([.,][0-9]+)?$"), x); x[b] <- gsub(binlik, "", x[b], fixed = TRUE) }',
                    '  suppressWarnings(as.numeric(sub(",", ".", x, fixed = TRUE)))', "}"]
        if "date" in types:
            origin = "1904-01-01" if f.from1904 else "1899-12-30"
            out += ['tarih <- function(x, bicim = "%d/%m/%Y", eksik = character()) {', '  x <- sub("[ T].*$", "", temiz(x, eksik)); out <- as.Date(rep(NA_character_, length(x)))',
                    '  seri <- grepl("^[0-9]{4,5}([.][0-9]+)?$", x); iso <- grepl("^[0-9]{4}[-/.]", x); yazi <- !seri & !iso & !is.na(x)',
                    f'  out[seri] <- as.Date(floor(as.numeric(x[seri])), origin = "{origin}")',
                    '  out[iso] <- as.Date(gsub("[/.]", "-", x[iso]), "%Y-%m-%d")',
                    '  nokta <- yazi & grepl(".", x, fixed = TRUE)', '  out[nokta] <- as.Date(x[nokta], "%d.%m.%Y")',
                    '  yazi <- yazi & !nokta; out[yazi] <- as.Date(gsub("-", "/", x[yazi]), bicim)', "  out", "}"]
        out += ["", f"df <- data.frame(satir = seq_len(nrow(ham)))[, 0]"]
        for c in f.columns:
            name, more = names[(c.id, ONLY.id)], f", eksik = {_vec(c.missing)}" if c.missing else ""
            src = f"ham[[{self._where(c)}]]"
            if c.var_type == "numeric":
                line = f"sayi({src}{more}" + (f', binlik = "{c.big}"' if c.big else "") + ")"
            elif c.var_type == "date":
                line = f"tarih({src}" + (', "%m/%d/%Y"' if c.order == "mdy" else "") + more + ")"
            else:
                pairs = [(raw, o["label"]) for o in c.options for raw in o["raws"]]
                line = f"factor(temiz({src}{more}), levels = {_vec(r for r, _ in pairs)},\n  labels = {_vec(t for _, t in pairs)})"
            out.append(f"df${name} <- {line}")
        return out

    def _where(self, c) -> str:
        """Sütun adıyla; ad boşsa, yineleniyorsa veya satır sonu içeriyorsa sırayla."""
        plain = c.src and not re.search(r"[\r\n\t\u00a0]", c.src) and c.src == c.src.strip() and not getattr(c, "twice", False)
        return f'"{_r_str(c.src)}"' if plain else str(c.id)


def _vec(items) -> str:
    return "c(" + ", ".join(f'"{_r_str(x)}"' for x in items) + ")"
