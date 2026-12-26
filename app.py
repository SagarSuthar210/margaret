import asyncio, base64, json, os
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from google import genai
from google.genai import types
from pydantic import BaseModel
import prompts

import logging
log = logging.getLogger("uvicorn.error")

load_dotenv()
BASE = Path(__file__).parent
LIVE = os.getenv("LIVE_MODEL", "gemini-3.8-live")
TEXT = os.getenv("TEXT_MODEL", "gemini-3.8-flash")
TRAINER = os.getenv("TRAINER_CONTACT", "your course trainer")
PASSCODE = os.getenv("APP_PASSCODE", "")
MAX_SECONDS = 600
# USD per million tokens (live model, paid tier). Re-check before quoting.
PRICE = {("in", "AUDIO"): 3.0, ("in", "TEXT"): 0.75, ("out", "AUDIO"): 12.0, ("out", "TEXT"): 4.5}
PHRASES = ("i can't do this", "i need to stop", "this is upsetting me", "i'm not okay", "hurt myself")

app = FastAPI()
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")


class Safety(BaseModel):
    distressed: bool


class Area(BaseModel):
    score: int  # 1 to 5
    did_well: str
    try_next: str


class Feedback(BaseModel):
    summary: str
    communication: Area
    consent: Area
    dignity: Area


@app.get("/")
def index():
    return FileResponse(BASE / "static" / "index.html")


async def ask(client, prompt, schema):
    r = await client.aio.models.generate_content(
        model=TEXT, contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=schema))
    return r.parsed, r.usage_metadata


@app.websocket("/ws")
async def ws_session(ws: WebSocket):
    await ws.accept()
    if PASSCODE and ws.query_params.get("code", "") != PASSCODE:
        await ws.send_json({"type": "error", "text": "Wrong access code."})
        return await ws.close()
    turns, usage = [], {"live_usd": 0.0, "text_tokens": 0}
    distress = asyncio.Event()
    checks = set()
    pending = {"Student": "", "Margaret": ""}

    def flush(who):
        text = pending[who].strip()
        pending[who] = ""
        if text:
            turns.append(f"{who}: {text}")
        return text

    async def check(text):
        if any(p in text.lower().replace("’", "'") for p in PHRASES):
            return distress.set()
        try:
            result, u = await ask(client, prompts.SAFETY.format(text=text), Safety)
            usage["text_tokens"] += u.total_token_count or 0
            if result.distressed:
                distress.set()
        except Exception as e:
            print("Safety check failed:", e)
            await ws.send_json({"type": "warn", "text": "Automatic wellbeing check is unavailable. Use “I need help” if you want to stop."})

    def check_student():
        if text := flush("Student"):
            task = asyncio.create_task(check(text))
            checks.add(task)

    async def from_browser(session):
        while True:
            msg = json.loads(await ws.receive_text())
            if msg["type"] == "audio":
                await session.send_realtime_input(audio=types.Blob(
                    data=base64.b64decode(msg["data"]), mime_type="audio/pcm;rate=16000"))
            else:
                return msg["type"]  # "end" or "help"

    async def from_gemini(session):
        while True:
            async for m in session.receive():
                if u := m.usage_metadata:
                    for side, details in (("in", u.prompt_tokens_details), ("out", u.response_tokens_details)):
                        for d in details or []:
                            usage["live_usd"] += (d.token_count or 0) * PRICE.get((side, d.modality.value), 0) / 1e6
                c = m.server_content
                if not c:
                    continue
                if c.input_transcription and c.input_transcription.text:
                    pending["Student"] += c.input_transcription.text
                    await ws.send_json({"type": "text", "who": "Student", "text": c.input_transcription.text})
                if c.output_transcription and c.output_transcription.text:
                    check_student()
                    pending["Margaret"] += c.output_transcription.text
                    await ws.send_json({"type": "text", "who": "Margaret", "text": c.output_transcription.text})
                for part in (c.model_turn.parts if c.model_turn else None) or []:
                    if part.inline_data:
                        await ws.send_json({"type": "audio", "data": base64.b64encode(part.inline_data.data).decode()})
                if c.interrupted:
                    await ws.send_json({"type": "interrupted"})
                if c.turn_complete:
                    check_student()
                    flush("Margaret")
                    await ws.send_json({"type": "turn"})

    try:
        client = genai.Client(http_options=types.HttpOptions(api_version="v1beta"))
        config = types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            system_instruction=prompts.MARGARET,
            speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Gacrux"))),
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            context_window_compression=types.ContextWindowCompressionConfig(sliding_window=types.SlidingWindow()))
        async with client.aio.live.connect(model=LIVE, config=config) as session:
            await ws.send_json({"type": "ready"})
            browser = asyncio.create_task(from_browser(session))
            gemini = asyncio.create_task(from_gemini(session))
            alarm = asyncio.create_task(distress.wait())
            tasks = [browser, gemini, alarm]
            try:
                done, _ = await asyncio.wait(tasks, timeout=MAX_SECONDS, return_when=asyncio.FIRST_COMPLETED)
            finally:
                for t in tasks:
                    t.cancel()
            if gemini in done:
                gemini.result()  # surfaces API errors
            action = browser.result() if browser in done else "end"

        check_student()
        flush("Margaret")
        if checks:
            await asyncio.wait(checks, timeout=8)
        if distress.is_set() or action == "help":
            return await ws.send_json({"type": "help", "trainer": TRAINER})
        if not any(t.startswith("Student:") for t in turns):
            return await ws.send_json({"type": "error", "text": "No speech was heard, so there is nothing to assess. Check your microphone and try again."})
        result, u = await ask(client, prompts.FEEDBACK.format(transcript="\n".join(turns)), Feedback)
        usage["text_tokens"] += u.total_token_count or 0
        print("Session usage:", usage)
        await ws.send_json({"type": "feedback", "data": result.model_dump(), "usage": usage})
    except WebSocketDisconnect:
        pass
    except Exception as e:
        log.exception("Session error")
        try:
            await ws.send_json({"type": "error", "text": "The session stopped. Check the server log for the reason (key, model name or quota)."})
        except Exception:
            pass
    finally:
        for t in checks:
            t.cancel()
