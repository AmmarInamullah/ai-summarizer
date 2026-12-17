import logging
import uuid

from flask import Blueprint, current_app, jsonify, render_template, request, session

from .extensions import limiter
from .hf_client import SummarizerError, summarize
from .history import HistoryUnavailable

logger = logging.getLogger(__name__)

bp = Blueprint('summarizer', __name__)

MIN_CHARS = 50
MAX_CHARS = 2000


def error(message, status):
    return jsonify({'error': message}), status


def browser_session_id():
    """A random id kept in Flask's signed session cookie, so the browser cannot forge another id."""
    if 'sid' not in session:
        session['sid'] = uuid.uuid4().hex
        session.permanent = True
    return session['sid']


def history_store():
    return current_app.extensions.get('history_store')


@bp.get('/')
def index():
    return render_template('index.html', min_chars=MIN_CHARS, max_chars=MAX_CHARS)


@bp.post('/api/summarize')
@limiter.limit(lambda: current_app.config['SUMMARIZE_RATE_LIMIT'])
def create_summary():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('text'), str):
        return error('Send JSON like {"text": "..."}.', 400)

    text = data['text'].strip()
    if len(text) < MIN_CHARS:
        return error(f'Please enter at least {MIN_CHARS} characters.', 400)
    if len(text) > MAX_CHARS:
        return error(f'Please keep the text under {MAX_CHARS} characters.', 400)

    try:
        summary = summarize(
            text,
            api_key=current_app.config['HF_API_KEY'],
            model=current_app.config['HF_MODEL'],
            timeout_seconds=current_app.config['HF_TIMEOUT_SECONDS'],
        )
    except SummarizerError as exc:
        return error(exc.public_message, exc.status)

    saved = False
    store = history_store()
    if store is not None:
        try:
            store.add(browser_session_id(), text, summary)
            saved = True
        except HistoryUnavailable:
            pass  # The summary is still useful even if history could not be saved.

    logger.info('Summarised %s characters (history saved: %s)', len(text), saved)
    return jsonify({'summary': summary, 'saved_to_history': saved})


@bp.get('/api/history')
def list_history():
    store = history_store()
    if store is None:
        return jsonify({'items': [], 'enabled': False})
    try:
        items = store.recent(browser_session_id())
    except HistoryUnavailable:
        return error('History is unavailable right now.', 503)
    return jsonify({'items': items, 'enabled': True})


@bp.delete('/api/history')
def clear_history():
    store = history_store()
    if store is None:
        return jsonify({'deleted': 0})
    try:
        deleted = store.clear(browser_session_id())
    except HistoryUnavailable:
        return error('History is unavailable right now.', 503)
    return jsonify({'deleted': deleted})
