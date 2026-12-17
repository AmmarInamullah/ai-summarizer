import pytest
import requests
from mongomock import MongoClient as MockClient
from pymongo.errors import ServerSelectionTimeoutError

from .conftest import HF_URL, LONG_TEXT


def summarize(client, text=LONG_TEXT):
    return client.post('/api/summarize', json={'text': text})


class TestInputValidation:
    def test_valid_text_returns_a_summary(self, client, hf_ok):
        response = summarize(client)
        assert response.status_code == 200
        assert response.json['summary'] == 'Cities face worse traffic as they grow.'
        assert hf_ok.last_request.json() == {'inputs': LONG_TEXT}
        assert hf_ok.last_request.headers['Authorization'] == 'Bearer test-key'

    @pytest.mark.parametrize('text', ['too short', ' ' * 100 + 'short' + ' ' * 100])
    def test_text_under_50_characters_is_rejected(self, client, text, hf_ok):
        response = summarize(client, text)
        assert response.status_code == 400
        assert 'at least 50' in response.json['error']
        assert not hf_ok.called

    def test_text_at_the_limits_is_accepted(self, client, hf_ok):
        assert summarize(client, 'a' * 50).status_code == 200
        assert summarize(client, 'a' * 2000).status_code == 200

    def test_text_over_2000_characters_is_rejected(self, client, hf_ok):
        response = summarize(client, 'a' * 2001)
        assert response.status_code == 400
        assert 'under 2000' in response.json['error']
        assert not hf_ok.called

    @pytest.mark.parametrize('body', [None, 'not json', '[]', '{"text": 123}', '{"other": "x"}'])
    def test_bad_request_bodies_are_rejected(self, client, body):
        response = client.post('/api/summarize', data=body, content_type='application/json')
        assert response.status_code == 400
        assert 'error' in response.json

    def test_requests_over_16_kb_are_rejected(self, client):
        response = client.post('/api/summarize', json={'text': 'a' * 20_000})
        assert response.status_code == 413


class TestProviderErrors:
    def test_missing_api_key_returns_503(self, make_app):
        client = make_app(HF_API_KEY='').test_client()
        response = summarize(client)
        assert response.status_code == 503
        assert 'not configured' in response.json['error']

    def test_provider_error_returns_502_not_a_fake_summary(self, client, requests_mock):
        requests_mock.post(HF_URL, status_code=503, json={'error': 'Model is loading'})
        response = summarize(client)
        assert response.status_code == 502
        assert 'summary' not in response.json

    def test_timeout_returns_504(self, client, requests_mock):
        requests_mock.post(HF_URL, exc=requests.exceptions.ReadTimeout)
        response = summarize(client)
        assert response.status_code == 504

    def test_connection_error_returns_502(self, client, requests_mock):
        requests_mock.post(HF_URL, exc=requests.exceptions.ConnectionError)
        assert summarize(client).status_code == 502

    @pytest.mark.parametrize('payload', [{}, [], [{}], [{'summary_text': '   '}], 'text'])
    def test_unexpected_response_shape_returns_502(self, client, requests_mock, payload):
        requests_mock.post(HF_URL, json=payload)
        assert summarize(client).status_code == 502

    def test_user_text_is_not_written_to_logs(self, client, hf_ok, caplog):
        secret_sentence = 'My private medical note that must never be logged ' * 2
        caplog.set_level('DEBUG')
        summarize(client, secret_sentence)
        assert 'private medical note' not in caplog.text


class TestHistory:
    def test_history_lists_own_summaries_newest_first(self, client, requests_mock):
        for index in range(3):
            requests_mock.post(HF_URL, json=[{'summary_text': f'summary {index}'}])
            summarize(client, f'{index} ' + LONG_TEXT)
        items = client.get('/api/history').json['items']
        assert [item['summary'] for item in items] == ['summary 2', 'summary 1', 'summary 0']

    def test_two_browsers_never_see_each_others_history(self, app, hf_ok):
        alice, bob = app.test_client(), app.test_client()
        summarize(alice)
        assert len(alice.get('/api/history').json['items']) == 1
        assert bob.get('/api/history').json['items'] == []

    def test_history_is_limited_to_10_items(self, client, hf_ok):
        for index in range(12):
            summarize(client, f'{index:02d} ' + LONG_TEXT)
        assert len(client.get('/api/history').json['items']) == 10

    def test_same_text_twice_is_stored_once(self, client, hf_ok):
        summarize(client)
        summarize(client)
        assert len(client.get('/api/history').json['items']) == 1

    def test_only_a_200_character_preview_is_stored(self, client, hf_ok, collection):
        summarize(client, 'x' * 1500)
        assert len(collection.find_one()['text']) == 200

    def test_clear_history_only_deletes_own_records(self, app, hf_ok):
        alice, bob = app.test_client(), app.test_client()
        summarize(alice)
        summarize(bob)
        assert bob.delete('/api/history').json == {'deleted': 1}
        assert bob.get('/api/history').json['items'] == []
        assert len(alice.get('/api/history').json['items']) == 1

    def test_records_expire_after_retention_period(self, client, hf_ok, collection):
        summarize(client)
        ttl_indexes = [index for index in collection.index_information().values() if 'expireAfterSeconds' in index]
        assert ttl_indexes and ttl_indexes[0]['expireAfterSeconds'] == 30 * 24 * 3600

    def test_session_cookie_is_signed_and_http_only(self, client, hf_ok):
        response = summarize(client)
        cookie = response.headers['Set-Cookie']
        assert 'HttpOnly' in cookie
        assert 'SameSite=Lax' in cookie

    def test_history_disabled_without_database(self, make_app, hf_ok):
        client = make_app(with_history=False).test_client()
        response = summarize(client)
        assert response.status_code == 200
        assert response.json['saved_to_history'] is False
        assert client.get('/api/history').json == {'items': [], 'enabled': False}

    def test_database_down_still_returns_summary(self, make_app, hf_ok, monkeypatch):
        broken = MockClient().db.history

        def fail(*args, **kwargs):
            raise ServerSelectionTimeoutError('no database')

        for method in ('update_one', 'find', 'create_index', 'delete_many'):
            monkeypatch.setattr(broken, method, fail)
        client = make_app().test_client()
        client.application.extensions['history_store'].collection = broken
        response = summarize(client)
        assert response.status_code == 200
        assert response.json['saved_to_history'] is False
        assert client.get('/api/history').status_code == 503


class TestRateLimitAndPages:
    def test_rate_limit_returns_429(self, make_app, hf_ok):
        client = make_app(RATELIMIT_ENABLED=True, SUMMARIZE_RATE_LIMIT='2 per minute').test_client()
        assert summarize(client).status_code == 200
        assert summarize(client).status_code == 200
        response = summarize(client)
        assert response.status_code == 429
        assert 'Too many requests' in response.json['error']

    def test_home_page_loads_with_limits(self, client):
        response = client.get('/')
        assert response.status_code == 200
        assert b'const MAX_CHARS = 2000' in response.data
        assert b'innerHTML =' not in response.data

    def test_unknown_route_returns_json_404(self, client):
        response = client.get('/nope')
        assert response.status_code == 404
        assert response.json == {'error': 'Not found.'}
