import os
import json
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel
from google import genai

app = FastAPI(title="My AI Agent API", version="1.0.0")

API_SECRET = os.environ.get("AGENT_API_KEY", "change-me")
GEMINI_KEY = os.environ.get("GEMINI_API_KEY")


class AgentRequest(BaseModel):
    text: str
    platform: str = "windows"
    user_id: str = "default"


class AgentResponse(BaseModel):
    action: str
    target: str = ""
    install_if_missing: bool = True
    lang: str = "uz"
    reply: str


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/agent", response_model=AgentResponse)
def agent_endpoint(req: AgentRequest, x_api_key: str | None = Header(default=None)):
    if API_SECRET != "change-me" and x_api_key != API_SECRET:
        raise HTTPException(status_code=401, detail="Invalid API key")

    text = req.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Empty text")

    if not GEMINI_KEY:
        low = text.lower()
        if "misery" in low or "musiqa" in low:
            return AgentResponse(
                action="play_music",
                target="misery pupsies",
                lang="uz",
                reply="Misery musiqasini qo'yaman.",
            )
        if "xabar" in low:
            return AgentResponse(
                action="read_messages",
                target="telegram",
                lang="uz",
                reply="Xabarlar tekshirilmoqda.",
            )
        for app_name in ("telegram", "youtube", "discord", "chrome"):
            if app_name in low:
                return AgentResponse(
                    action="open_app",
                    target=app_name,
                    install_if_missing=True,
                    lang="uz",
                    reply=f"{app_name} tekshirilmoqda.",
                )
        return AgentResponse(action="chat", lang="uz", reply="GEMINI_API_KEY sozlanmagan.")

    client = genai.Client(api_key=GEMINI_KEY)
    prompt = f"""
Foydalanuvchi buyrug'ini tahlil qil va FAQAT JSON qaytar.
Platforma: {req.platform}
Buyruq: {text}

Action lar: open_app, download_app, play_music, read_messages, chat.
JSON:
{{"action":"...","target":"...","install_if_missing":true,"lang":"uz","reply":"..."}}
"""
    resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
    raw = (resp.text or "").strip()
    if raw.startswith("```"):
        raw = raw.strip("`").replace("json", "", 1).strip()

    try:
        return AgentResponse(**json.loads(raw))
    except Exception:
        return AgentResponse(action="chat", lang="uz", reply=raw[:400])
