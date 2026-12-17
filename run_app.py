import os
import sys
import threading
import time
import webbrowser
import uvicorn

def resource_path(relative_path: str) -> str:
    """PyInstaller paket içindeki dosya yolunu bulur."""
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)

# main import edilmeden önce çalışma dizinini ayarla
from main import app

def open_browser():
    time.sleep(1.5)
    webbrowser.open("http://127.0.0.1:8000")

if __name__ == "__main__":
    threading.Thread(target=open_browser, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
    