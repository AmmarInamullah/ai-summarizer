# AI Summarizer

[![CI](https://github.com/AmmarInamullah/ai-summarizer/actions/workflows/ci.yml/badge.svg)](https://github.com/AmmarInamullah/ai-summarizer/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12%2B-blue)
![Flask](https://img.shields.io/badge/Flask-3.1-black)

A small web app that summarises a paragraph or short article (50–2,000 characters) using a Hugging Face summarisation model (`google/pegasus-xsum` by default). Each browser keeps a private history of its last 10 summaries in MongoDB.

I built this to practise building a backend around an external AI API: input validation, handling a slow or failing provider, storing data per user, and testing all of that without calling the real services.

**Live demo:** https://AmmarInamullah.pythonanywhere.com

## Features

- Paste text, get a one-paragraph summary.
- A live character counter, plus the same 50–2,000 character limits enforced on the server.
- **Per-browser history:** each browser gets a random ID in a signed, HttpOnly cookie, and only sees its own summaries. There are no user accounts, so clearing cookies starts a new history.
- "Clear my history" deletes only your own records. Records are also deleted automatically after 30 days (MongoDB TTL index).
- Clear errors when the AI service is down or slow. Error messages are never passed off as a summary.

## How it works

```mermaid
flowchart LR
    Browser -- "POST /api/summarize" --> Flask
    Flask -- validate 50–2000 chars --> Flask
    Flask -- "text" --> HF[Hugging Face Inference API]
    HF -- summary --> Flask
    Flask -- "save (session id, 200-char preview, summary)" --> Mongo[(MongoDB Atlas)]
    Browser -- "GET / DELETE /api/history" --> Flask
```

| File | Responsibility |
| --- | --- |
| `summarizer/__init__.py` | App factory: configuration, MongoDB connection, rate limiter, JSON error handlers |
| `summarizer/routes.py` | HTTP endpoints and input validation |
| `summarizer/hf_client.py` | Calls Hugging Face and turns failures into clear error types |
| `summarizer/history.py` | Saves, lists and clears history for one browser session |
| `templates/index.html` | Single-page UI (HTML, CSS, vanilla JavaScript) |

### API

| Method and path | Body | Success | Errors |
| --- | --- | --- | --- |
| `POST /api/summarize` | `{"text": "..."}` | `200 {"summary", "saved_to_history"}` | `400` invalid input, `413` over 16 KB, `429` rate limit, `502` provider error, `503` not configured, `504` provider timeout |
| `GET /api/history` | — | `200 {"items": [...], "enabled": true}` | `503` database unavailable |
| `DELETE /api/history` | — | `200 {"deleted": n}` | `503` database unavailable |

### Safety measures

- Input limits are checked on the server, and request bodies are capped at 16 KB.
- Each IP address can make at most 10 summary requests per minute.
- History is scoped to a server-generated session ID that the browser cannot edit (Flask signs the cookie).
- Only the first 200 characters of each text are stored, and records expire after 30 days.
- The user's text is never written to the logs.
- The page uses `textContent`, never `innerHTML`, so saved text cannot run as code in the browser.
- The UI and API share one origin, so the app doesn't enable cross-origin requests (CORS) at all.

## Run it locally

```bash
git clone https://github.com/AmmarInamullah/ai-summarizer.git
cd ai-summarizer
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux
pip install -r requirements.txt
copy .env.example .env         # Windows  (macOS / Linux: cp .env.example .env)
```

Fill in `.env` (see [`.env.example`](.env.example)):

| Variable | Required | Notes |
| --- | --- | --- |
| `HF_API_KEY` | Yes | Free token from https://huggingface.co/settings/tokens ("Read" access) |
| `MONGODB_URI` | No | MongoDB Atlas connection string. Without it the app works but history is off. |
| `FLASK_SECRET_KEY` | Recommended | Signs the session cookie. Generate with `python -c "import secrets; print(secrets.token_hex(32))"` |
| `SESSION_COOKIE_SECURE` | — | `false` for local `http://`; leave `true` (default) in production |
| `HF_MODEL` | No | Defaults to `google/pegasus-xsum` |

Then run `python app.py` and open http://127.0.0.1:5000.

For production, `gunicorn app:app` works, and PythonAnywhere can import `app` from `app.py`.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
ruff check .
```

34 tests run without network access or a real database: Hugging Face is replaced with `requests-mock` and MongoDB with `mongomock`. They cover input limits and bad JSON, oversized requests, a missing API key, provider errors, timeouts and unexpected responses, two browsers never seeing each other's history, clearing history, the 30-day expiry index, the database being down, the rate limit, and that user text never appears in the logs. GitHub Actions runs them on every push and pull request.

## Known limitations

- History is per browser, not per person. Real accounts would need login.
- The rate limit is kept in memory, so it resets when the server restarts and isn't shared between workers.
- Free Hugging Face models can be slow on the first request (they "cold start").
- `pegasus-xsum` writes one-sentence summaries. A longer-form model would suit long articles better.

## What I would build next

1. User accounts so history follows a person across devices.
2. A choice between short and detailed summaries, using a second model.
3. A React front end with streaming output.
