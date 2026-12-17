"""AI Summarizer: a Flask app that summarises text with a Hugging Face model."""
import logging
import os
import secrets
from datetime import timedelta

from dotenv import load_dotenv
from flask import Flask, jsonify
from pymongo import MongoClient

from .extensions import limiter
from .history import HistoryStore
from .routes import bp

logger = logging.getLogger(__name__)


def env_bool(name, default):
    return os.environ.get(name, str(default)).strip().lower() in {'1', 'true', 'yes', 'on'}


def build_config():
    secret_key = os.environ.get('FLASK_SECRET_KEY')
    if not secret_key:
        logger.warning('FLASK_SECRET_KEY is not set; using a random key (history resets on restart).')
        secret_key = secrets.token_hex(32)
    return {
        'SECRET_KEY': secret_key,
        'HF_API_KEY': os.environ.get('HF_API_KEY', ''),
        'HF_MODEL': os.environ.get('HF_MODEL', 'google/pegasus-xsum'),
        'HF_TIMEOUT_SECONDS': float(os.environ.get('HF_TIMEOUT_SECONDS', '30')),
        'MONGODB_URI': os.environ.get('MONGODB_URI', ''),
        'MONGODB_DB': os.environ.get('MONGODB_DB', 'ai_summarizer'),
        'HISTORY_RETENTION_DAYS': int(os.environ.get('HISTORY_RETENTION_DAYS', '30')),
        'SUMMARIZE_RATE_LIMIT': os.environ.get('SUMMARIZE_RATE_LIMIT', '10 per minute'),
        # Requests bigger than 16 KB are rejected before any processing.
        'MAX_CONTENT_LENGTH': 16 * 1024,
        'SESSION_COOKIE_HTTPONLY': True,
        'SESSION_COOKIE_SAMESITE': 'Lax',
        'SESSION_COOKIE_SECURE': env_bool('SESSION_COOKIE_SECURE', True),
        'PERMANENT_SESSION_LIFETIME': timedelta(days=30),
    }


def create_app(config_overrides=None, history_collection=None):
    load_dotenv()
    app = Flask(__name__, template_folder='../templates')
    app.config.update(build_config())
    if config_overrides:
        app.config.update(config_overrides)

    if history_collection is None and app.config['MONGODB_URI']:
        client = MongoClient(app.config['MONGODB_URI'], serverSelectionTimeoutMS=3000)
        history_collection = client[app.config['MONGODB_DB']]['history']
    if history_collection is not None:
        app.extensions['history_store'] = HistoryStore(
            history_collection, retention_days=app.config['HISTORY_RETENTION_DAYS']
        )
    else:
        logger.warning('MONGODB_URI is not set; history is disabled.')

    limiter.init_app(app)
    app.register_blueprint(bp)

    register_error_handlers(app)
    return app


def register_error_handlers(app):
    @app.errorhandler(413)
    def too_large(_error):
        return jsonify({'error': 'Request is too large.'}), 413

    @app.errorhandler(429)
    def too_many(_error):
        return jsonify({'error': 'Too many requests. Please wait a minute and try again.'}), 429

    @app.errorhandler(404)
    def not_found(_error):
        return jsonify({'error': 'Not found.'}), 404

    @app.errorhandler(405)
    def wrong_method(_error):
        return jsonify({'error': 'Method not allowed.'}), 405

    @app.errorhandler(500)
    def server_error(_error):
        return jsonify({'error': 'Something went wrong on the server.'}), 500
