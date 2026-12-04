"""Arranque de la Web App CSCO Financial & AI Valuation Suite."""

import os
import sys
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn

APP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR))


def _open_browser():
    time.sleep(1.5)
    webbrowser.open("http://127.0.0.1:8000")


if __name__ == "__main__":
    os.chdir(APP_DIR)
    if "--no-browser" not in sys.argv:
        threading.Thread(target=_open_browser, daemon=True).start()
    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=False)
