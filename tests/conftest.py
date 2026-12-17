import mongomock
import pytest

from summarizer import create_app
from summarizer.extensions import limiter
from summarizer.hf_client import API_URL_TEMPLATE

HF_URL = API_URL_TEMPLATE.format(model='test/model')
LONG_TEXT = (
    'Urban transport is one of the biggest challenges for modern cities. As populations grow, '
    'traffic gets worse, commutes get longer and air quality drops.'
)


@pytest.fixture
def collection():
    return mongomock.MongoClient().db.history


@pytest.fixture
def make_app(collection):
    def factory(with_history=True, **overrides):
        config = {
            'TESTING': True,
            'SECRET_KEY': 'test-secret',
            'HF_API_KEY': 'test-key',
            'HF_MODEL': 'test/model',
            'SESSION_COOKIE_SECURE': False,
            'RATELIMIT_ENABLED': False,
        }
        config.update(overrides)
        app = create_app(config, history_collection=collection if with_history else None)
        if config['RATELIMIT_ENABLED']:
            limiter.reset()  # start with empty rate-limit counters
        return app

    return factory


@pytest.fixture
def app(make_app):
    return make_app()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def hf_ok(requests_mock):
    return requests_mock.post(HF_URL, json=[{'summary_text': 'Cities face worse traffic as they grow.'}])
