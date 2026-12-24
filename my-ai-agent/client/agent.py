import os
import sys
import asyncio
import subprocess
import urllib.parse
import webbrowser
from pathlib import Path

import requests
import edge_tts
import pygame

API_URL = os.environ.get("AGENT_API_URL", "[http://127.0.0.1:8000/agent](http://127.0.0.1:8000/agent)")
API_KEY = os.environ.get("AGENT_API_KEY", "change-me")

DOWNLOAD_DIR = Path(os.environ.get("TEMP", ".")) / "ai_agent_downloads"
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

APP_CATALOG = {
    "telegram": {
        "exe": Path(os.environ.get("APPDATA", "")) / "Telegram Desktop" / "Telegram.exe",
        "winget": "Telegram.TelegramDesktop",
        "url": "[https://telegram.org/dl/desktop/win64](https://telegram.org/dl/desktop/win64)",
        "file": "TelegramSetup.exe",
    },
    "chrome": {
        "exe": Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
        "winget": "Google.Chrome",
        "url": "[https://www.google.com/chrome/](https://www.google.com/chrome/)",
        "file": "ChromeSetup.exe",
    },
}


def voice_for(lang: str) -> str:
    lang = (lang or "uz").lower()
    if lang.startswith("ru"):
        return "ru-RU-SvetlanaNeural"
    if lang.startswith("en"):
        return "en-US-AriaNeural"
    if lang.startswith("tr"):
        return "tr-TR-EmelNeural"
    return "uz-UZ-MadinaNeural"


async def speak(text: str, lang: str = "uz"):
    if not text:
        return
    mp3 = DOWNLOAD_DIR / "reply.mp3"
    try:
        comm = edge_tts.Communicate(text, voice_for(lang))
        await comm.save(str(mp3))
        pygame.mixer.init()
        pygame.mixer.music.load(str(mp3))
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            await asyncio.sleep(0.1)
        pygame.mixer.quit()
    except Exception:
        print(f"[AI]: {text}")


def download_app(app_key: str) -> str:
    info = APP_CATALOG.get(app_key)
    if not info:
        webbrowser.open(f"[https://www.google.com/search?q=](https://www.google.com/search?q=){urllib.parse.quote(app_key + ' download')}")
        return f"{app_key} qidirildi."

    try:
        r = subprocess.run(
            ["winget", "install", "--id", info["winget"], "-e", "--silent"],
            capture_output=True, text=True, timeout=180
        )
        if r.returncode == 0:
            return f"{app_key} o'rnatildi."
    except Exception:
        pass

    out = DOWNLOAD_DIR / info["file"]
    try:
        with requests.get(info["url"], stream=True, timeout=60) as resp:
            resp.raise_for_status()
            with open(out, "wb") as f:
                for chunk in resp.iter_content(8192):
                    if chunk:
                        f.write(chunk)
        os.startfile(str(out))
        return f"{app_key} yuklab olindi."
    except Exception:
        webbrowser.open(info["url"])
        return f"{app_key} yuklab olish sahifasi ochildi."


def open_or_install(app_name: str, install_if_missing: bool = True) -> str:
    key = (app_name or "").strip().lower()
    if key == "youtube":
        webbrowser.open("[https://www.youtube.com](https://www.youtube.com)")
        return "YouTube ochildi."

    info = APP_CATALOG.get(key)
    if info and info["exe"].exists():
        subprocess.Popen([str(info["exe"])])
        return f"{app_name} ochildi."

    if install_if_missing:
        return download_app(key)
    return f"{app_name} o'rnatilmagan."


def run_command(text: str):
    res = requests.post(
        API_URL,
        headers={"x-api-key": API_KEY},
        json={"text": text, "platform": "windows"},
        timeout=30,
    )
    res.raise_for_status()
    data = res.json()

    action = data.get("action")
    target = data.get("target", "")
    lang = data.get("lang", "uz")
    reply = data.get("reply", "")

    extra = ""
    if action in ("open_app", "download_app"):
        extra = open_or_install(target, bool(data.get("install_if_missing", True)))
    elif action == "play_music":
        q = urllib.parse.quote(f"{target or 'misery pupsies'} audio")
        webbrowser.open(f"[https://www.youtube.com/results?search_query=](https://www.youtube.com/results?search_query=){q}")
        extra = "Musiqa ochildi."

    final = f"{reply} {extra}".strip()
    print(final)
    asyncio.run(speak(final, lang))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run_command(" ".join(sys.argv[1:]))
    else:
        while True:
            msg = input("> ").strip()
            if not msg or msg.lower() in ("exit", "chiqish"):
                break
            run_command(msg)
