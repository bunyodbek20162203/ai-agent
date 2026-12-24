import os
import re
import sqlite3
from pathlib import Path
from typing import Optional

import requests
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "ai_api_memory.db"

API_KEY = os.environ.get("MY_AI_API_KEY", "my-secret-key")
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434/api/chat")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:3b")

app = FastAPI(title="AI API", version="1.0.0")


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS inbox (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                app TEXT NOT NULL,
                sender TEXT NOT NULL,
                text TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL
            )
            """
        )


init_db()


class AgentIn(BaseModel):
    text: str
    platform: str = "windows"
    user_id: str = "default"


class AgentOut(BaseModel):
    engine: str
    action: str
    target: str = ""
    install_if_missing: bool = True
    lang: str = "uz"
    reply: str


class InboxIn(BaseModel):
    app: str = "telegram"
    sender: str = "Unknown"
    text: str


def check_auth(x_api_key: Optional[str]) -> None:
    if API_KEY and x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid x-api-key")


def detect_lang(text: str) -> str:
    if re.search(r"[а-яА-ЯёЁ]", text):
        return "ru"
    low = text.lower()
    if any(w in low for w in ("open ", "play ", "download ", "messages", "what ")):
        return "en"
    if any(w in low for w in ("aç", "müzik", "indir", "mesaj")):
        return "tr"
    return "uz"


def ask_local_ollama(user_id: str, text: str) -> Optional[str]:
    try:
        with sqlite3.connect(DB_PATH) as conn:
            rows = conn.execute(
                "SELECT role, content FROM history WHERE user_id=? ORDER BY id DESC LIMIT 6",
                (user_id,),
            ).fetchall()
        messages = [{"role": r, "content": c} for r, c in reversed(rows)]
        messages.append({"role": "user", "content": text})

        resp = requests.post(
            OLLAMA_URL,
            json={"model": OLLAMA_MODEL, "messages": messages, "stream": False},
            timeout=15,
        )
        if resp.status_code == 200:
            data = resp.json()
            return (data.get("message") or {}).get("content")
    except Exception:
        return None
    return None


def save_turn(user_id: str, user_text: str, assistant_reply: str) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO history (user_id, role, content) VALUES (?, 'user', ?)",
            (user_id, user_text),
        )
        conn.execute(
            "INSERT INTO history (user_id, role, content) VALUES (?, 'assistant', ?)",
            (user_id, assistant_reply),
        )


@app.get("/health")
def health():
    return {"status": "ok", "api": "AI API"}


@app.post("/v1/inbox")
def add_inbox(item: InboxIn, x_api_key: Optional[str] = Header(default=None)):
    check_auth(x_api_key)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO inbox (app, sender, text) VALUES (?, ?, ?)",
            (item.app, item.sender, item.text),
        )
    return {"saved": True}


@app.post("/v1/agent", response_model=AgentOut)
def run_agent(req: AgentIn, x_api_key: Optional[str] = Header(default=None)):
    check_auth(x_api_key)
    text = req.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Empty text")

    lang = detect_lang(text)
    low = text.lower()
    install_if_missing = any(
        k in low for k in ("yuklab", "o'rnat", "install", "download", "скача", "indir")
    )

    # 1. Musiqa
    if "misery" in low or "musiqa" in low or "music" in low:
        song = "misery pupsies" if "misery" in low else text
        reply = "Misery musiqasini qo'yaman." if lang == "uz" else "Playing music."
        save_turn(req.user_id, text, reply)
        return AgentOut(
            engine="ai-api-local",
            action="play_music",
            target=song,
            lang=lang,
            reply=reply,
        )

    # 2. Xabarlar
    if any(k in low for k in ("xabar", "message", "сообщен", "kelibdi", "mesaj")):
        with sqlite3.connect(DB_PATH) as conn:
            rows = conn.execute(
                "SELECT app, sender, text FROM inbox ORDER BY id DESC LIMIT 3"
            ).fetchall()
        if rows:
            summary = " | ".join(f"{a} ({s}): {t}" for a, s, t in rows)
            reply = f"Oxirgi xabarlar: {summary}"
        else:
            reply = "Hozircha yangi xabar yo'q."
        save_turn(req.user_id, text, reply)
        return AgentOut(
            engine="ai-api-local",
            action="read_messages",
            target="all",
            lang=lang,
            reply=reply,
        )

    # 3. Ilovani ochish / yo'q bo'lsa yuklash
    for app_name in ("telegram", "youtube", "discord", "chrome", "spotify"):
        if app_name in low:
            action = (
                "download_app"
                if ("faqat yuklab" in low or low.startswith("download "))
                else "open_app"
            )
            reply = f"{app_name} tekshirilmoqda."
            save_turn(req.user_id, text, reply)
            return AgentOut(
                engine="ai-api-local",
                action=action,
                target=app_name,
                install_if_missing=install_if_missing or action == "open_app",
                lang=lang,
                reply=reply,
            )

    # 4. Umumiy suhbat (Ollama bo'lsa undan, bo'lmasa lokal javob)
    llm_reply = ask_local_ollama(req.user_id, text)
    if llm_reply:
        save_turn(req.user_id, text, llm_reply)
        return AgentOut(
            engine="ollama-via-ai-api",
            action="chat",
            lang=lang,
            reply=llm_reply,
        )

    fallback = (
        "AI API qabul qildi. Lokal model (Ollama) ulasangiz erkin savollarga "
        "ham chuqur javob beradi."
    )
    save_turn(req.user_id, text, fallback)
    return AgentOut(
        engine="ai-api-local",
        action="chat",
        lang=lang,
        reply=fallback,
    )
