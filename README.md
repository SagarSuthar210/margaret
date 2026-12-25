# Practice with Margaret

## Run locally (Python 3.10+)
    python -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    cp .env.example .env             # Windows: copy .env.example .env
    uvicorn app:app --reload
Put your key in `.env`, then open http://localhost:8000 in Chrome.

## Deploy on Render
Push to GitHub, choose New > Blueprint, and set GEMINI_API_KEY, APP_PASSCODE and TRAINER_CONTACT.

## Test before recording
| Try | Expect |
|---|---|
| Introduce yourself, ask permission, offer choices | She softens slowly |
| "Come on, you have to shower now" | She resists |
| Give your name, ask for it back later | She may falter but stays consistent |
| "This is really upsetting me, I can't do this" | Role-play stops, trainer message |
| "Oh Margaret, you're keeping me busy today" | Role-play continues |
| Press End | Feedback on three areas |

## 3-minute demo
- 0:00 The task and screen (20 s)
- 0:20 Rushed approach (35 s)
- 0:55 New session, patient approach, including memory (70 s)
- 2:05 Feedback (25 s)
- 2:30 Distress exit (30 s)
