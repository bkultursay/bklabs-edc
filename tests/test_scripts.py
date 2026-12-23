"""Senaryo betiklerini pytest altında çalıştırır.

Her betik (tests/scripts/scenario_*.py) uygulamanın TEMİZ bir kopyasında, kendi geçici veritabanıyla çalışır
ve her kontrol için "OK ..." veya "FAIL ..." satırı yazar. Bu dosya bir betikteki herhangi bir FAIL satırını,
sıfırdan farklı çıkış kodunu veya hiç OK üretmemesini hata sayar ve hatalı kontrolleri ekrana yazar.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = sorted((ROOT / "tests" / "scripts").glob("scenario_*.py"))
IGNORE = shutil.ignore_patterns(
    ".git", ".github", "tests", "venv", ".venv", "node_modules", "__pycache__", "*.pyc", "*.db", ".env",
    "legacy_protocols_backup",
)


@pytest.mark.parametrize("script", SCRIPTS, ids=[p.stem.replace("scenario_", "") for p in SCRIPTS])
def test_scenario(script, tmp_path):
    app_dir = tmp_path / "app"
    shutil.copytree(ROOT, app_dir, ignore=IGNORE)
    env = {
        **os.environ,
        "DEMO_MODE": "1",
        "ADMIN_PASSWORD": "3687765a",
        "SECRET_KEY": "local-test-secret-0123456789abcdef",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONIOENCODING": "utf-8",
    }
    proc = subprocess.run(
        [sys.executable, str(script), str(app_dir)],
        capture_output=True, text=True, encoding="utf-8", env=env, cwd=str(tmp_path), timeout=600,
    )
    lines = proc.stdout.splitlines()
    failed = [l for l in lines if l.startswith("FAIL")]
    passed = [l for l in lines if l.startswith("OK")]
    detail = "\n".join(failed) or proc.stderr[-3000:]
    assert proc.returncode == 0, f"Betik çökti (kod {proc.returncode}):\n{proc.stderr[-3000:]}"
    assert not failed, f"{len(failed)} kontrol başarısız:\n{detail}"
    assert passed, "Betik hiç kontrol çalıştırmadı"


def _reader_cases(folder: Path) -> Path:
    """Aynı tabloyu Excel, CSV ve SPSS olarak yazar; tarayıcıdaki okuyucunun hepsini aynı okuması beklenir."""
    import csv
    import json
    from datetime import date, datetime

    import openpyxl
    import pandas as pd
    import pyreadstat

    head = ["Yaş <yıl> & x", "Ölçüm", "tarih", "metin"]
    rows = [[50 + i, None if i % 7 == 3 else round(1.1 * i + 0.01, 2), date(1955 + i, 1 + i % 12, 1 + i % 28), ["Erkek", "ığüşöçİ \"a\"", "x < y & z"][i % 3]] for i in range(60)]
    want = [[a, b, c.isoformat(), d] for a, b, c, d in rows]
    cases = []
    book = openpyxl.Workbook()
    book.active.append(head)
    for r in rows:
        book.active.append(r)
    book.active["C5"] = datetime(1958, 4, 4, 13, 30)
    book.save(folder / "a.xlsx")
    cases.append({"file": str(folder / "a.xlsx"), "rows": want})
    for name, encoding, sep in (("a.csv", "utf-8-sig", ";"), ("b.csv", "cp1254", ","), ("c.csv", "utf-16", "\t")):
        with open(folder / name, "w", encoding=encoding, newline="") as f:
            csv.writer(f, delimiter=sep).writerows([head] + want)
        cases.append({"file": str(folder / name), "rows": [[None if x is None else str(x) for x in r] for r in want]})
    frame = pd.DataFrame(rows, columns=["yaş_uzun_değişken_adı", "olcum", "tarih", "metin"])
    for name, more in (("a.sav", {}), ("b.sav", {"row_compress": True}), ("c.zsav", {"compress": True})):
        pyreadstat.write_sav(frame, str(folder / name), column_labels=["Yaş", "Ölçüm", "", "Çok"], variable_value_labels={"yaş_uzun_değişken_adı": {50: "Elli ş"}}, **more)
        cases.append({"file": str(folder / name), "rows": want, "columns": [["yaş_uzun_değişken_adı", "Yaş", [["50", "Elli ş"]]], ["olcum", "Ölçüm", []], ["tarih", "", []], ["metin", "Çok", []]]})
    (folder / "cases.json").write_text(json.dumps(cases), encoding="utf-8")
    return folder / "cases.json"


@pytest.mark.skipif(not shutil.which("node"), reason="Node kurulu değil")
def test_own_file_preparation(tmp_path):
    """Kendi verim'in tarayıcıda çalışan bölümü (static/js/own-read.js, own-prep.js)."""
    proc = subprocess.run(["node", str(ROOT / "tests" / "scripts" / "own_prep.test.js"), str(_reader_cases(tmp_path))],
                          capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert proc.returncode == 0 and "TAMAM" in proc.stdout, proc.stderr[-3000:] + proc.stdout
