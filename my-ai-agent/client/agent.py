import asyncio
import os
import re
import subprocess
import sys
import tempfile
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any, Dict

import requests

API_URL = os.environ.get("AGENT_API_URL", "http://127.0.0.1:8000/v1/agent")
API_KEY = os.environ.get("AGENT_API_KEY", os.environ.get("MY_AI_API_KEY", "mening-kalitim"))
USER_ID = os.environ.get("AGENT_USER_ID", "default")
ENABLE_TTS = os.environ.get("AGENT_TTS", "0") == "1"

APP_COMMANDS: Dict[str, list[str]] = {
    "chrome": [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ],
    "discord": [
        str(Path.home() / "AppData/Local/Discord/Update.exe"),
    ],
    "spotify": [
        str(Path.home() / "AppData/Roaming/Spotify/Spotify.exe"),
    ],
    "telegram": [
        str(Path.home() / "AppData/Roaming/Telegram Desktop/Telegram.exe"),
    ],
}

APP_URLS: Dict[str, str] = {
    "youtube": "https://www.youtube.com",
    "discord": "https://discord.com/app",
    "spotify": "https://open.spotify.com",
    "telegram": "https://web.telegram.org",
    "chrome": "https://www.google.com",
}

WINGET_IDS: Dict[str, str] = {
    "chrome": "Google.Chrome",
    "discord": "Discord.Discord",
    "spotify": "Spotify.Spotify",
    "telegram": "Telegram.TelegramDesktop",
}


def speak_edge_tts(text: str, lang: str = "uz") -> None:
    if not ENABLE_TTS or not text:
        return
    try:
        import edge_tts  # type: ignore
    except ImportError:
        return

    voice_map = {
        "uz": "uz-UZ-MadinaNeural",
        "ru": "ru-RU-SvetlanaNeural",
        "en": "en-US-JennyNeural",
        "tr": "tr-TR-EmelNeural",
    }
    voice = voice_map.get(lang, "en-US-JennyNeural")
    tmp_path = Path(tempfile.gettempdir()) / "ai_agent_reply.mp3"

    async def _synth() -> None:
        communicate = edge_tts.Communicate(text, voice)
        await communicate.save(str(tmp_path))

    try:
        asyncio.run(_synth())
        if sys.platform.startswith("win") and tmp_path.exists():
            os.startfile(str(tmp_path))  # type: ignore[attr-defined]
    except Exception:
        pass


def open_local_app(target: str, install_if_missing: bool = True) -> str:
    name = target.strip().lower()
    for candidate in APP_COMMANDS.get(name, []):
        if Path(candidate).exists():
            subprocess.Popen([candidate], shell=False)
            return f"{name} ishga tushirildi."

    if sys.platform.startswith("win"):
        try:
            subprocess.Popen(["cmd", "/c", "start", "", name], shell=False)
            return f"{name} tizim orqali chaqirildi."
        except Exception:
            pass

    if install_if_missing and name in WINGET_IDS and sys.platform.startswith("win"):
        winget_id = WINGET_IDS[name]
        try:
            res = subprocess.run(
                [
                    "winget",
                    "install",
                    "--id",
                    winget_id,
                    "-e",
                    "--accept-package-agreements",
                    "--accept-source-agreements",
                ],
                capture_output=True,
                text=True,
                timeout=180,
            )
            if res.returncode == 0:
                return f"{name} winget orqali o'rnatildi."
        except Exception:
            pass

    if name in APP_URLS:
        webbrowser.open(APP_URLS[name])
        return f"{name} brauzerda ochildi."

    return f"{name} topilmadi."


def download_app(target: str) -> str:
    name = target.strip().lower()
    if name in WINGET_IDS and sys.platform.startswith("win"):
        winget_id = WINGET_IDS[name]
        try:
            res = subprocess.run(
                [
                    "winget",
                    "install",
                    "--id",
                    winget_id,
                    "-e",
                    "--accept-package-agreements",
                    "--accept-source-agreements",
                ],
                capture_output=True,
                text=True,
                timeout=180,
            )
            if res.returncode == 0:
                return f"{name} yuklab olindi va o'rnatildi."
        except Exception as e:
            return f"Yuklashda xato: {e}"
    if name in APP_URLS:
        webbrowser.open(APP_URLS[name])
        return f"{name} sahifasi ochildi."
    return f"{name} uchun yuklash manbasi topilmadi."


def play_music(query: str) -> str:
    clean = re.sub(r"\s+", " ", query).strip() or "music"
    url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(clean)
    webbrowser.open(url)
    return f"YouTube'da qidirildi: {clean}"


def send_command(text: str) -> Dict[str, Any]:
    headers = {"x-api-key": API_KEY}
    payload = {
        "text": text,
        "platform": "windows" if sys.platform.startswith("win") else sys.platform,
        "user_id": USER_ID,
    }
    resp = requests.post(API_URL, headers=headers, json=payload, timeout=30)
    resp.raise_for_status()
    return resp.json()


def execute_action(data: Dict[str, Any]) -> str:
    action = data.get("action", "chat")
    target = data.get("target", "")
    install_if_missing = bool(data.get("install_if_missing", True))
    reply = data.get("reply", "")
    lang = data.get("lang", "uz")

    if action == "open_app":
        status = open_local_app(target, install_if_missing=install_if_missing)
    elif action == "download_app":
        status = download_app(target)
    elif action == "play_music":
        status = play_music(target or reply)
    else:
        status = "OK"

    speak_edge_tts(reply, lang=lang)
    return f"[{data.get('engine', 'api')} | {action}] {reply} ({status})"


def main() -> None:
    print(f"AI Agent ulandi: {API_URL}")
    print("Chiqish uchun 'exit' yoki 'quit' yozing.")

    if len(sys.argv) > 1:
        prompt = " ".join(sys.argv[1:])
        data = send_command(prompt)
        print(execute_action(data))
        return

    while True:
        try:
            text = input("\nBuyruq> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text:
            continue
        if text.lower() in ("exit", "quit", "chiq"):
            break
        try:
            data = send_command(text)
            print(execute_action(data))
        except Exception as exc:
            print(f"Xato: {exc}")


if __name__ == "__main__":
    main()
