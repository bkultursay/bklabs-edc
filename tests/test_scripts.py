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
