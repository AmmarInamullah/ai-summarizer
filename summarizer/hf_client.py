"""Small client for the Hugging Face Inference API."""
import logging

import requests

logger = logging.getLogger(__name__)

API_URL_TEMPLATE = 'https://router.huggingface.co/hf-inference/models/{model}'


class SummarizerError(Exception):
    """A problem talking to the AI provider. `status` is the HTTP status to return."""

    status = 502
    public_message = 'The AI service could not create a summary. Please try again.'


class ProviderNotConfigured(SummarizerError):
    status = 503
    public_message = 'The summarizer is not configured on this server.'


class ProviderTimeout(SummarizerError):
    status = 504
    public_message = 'The AI service took too long to respond. Please try again.'


class ProviderUnavailable(SummarizerError):
    status = 502


def summarize(text, api_key, model, timeout_seconds=30, session=None):
    """Return a summary of `text`, or raise a SummarizerError subclass."""
    if not api_key:
        raise ProviderNotConfigured('HF_API_KEY is not set')

    http = session or requests
    url = API_URL_TEMPLATE.format(model=model)
    try:
        response = http.post(
            url,
            headers={'Authorization': f'Bearer {api_key}'},
            json={'inputs': text},
            timeout=timeout_seconds,
        )
    except requests.exceptions.Timeout as exc:
        logger.warning('Hugging Face request timed out after %ss', timeout_seconds)
        raise ProviderTimeout('timeout') from exc
    except requests.exceptions.RequestException as exc:
        logger.warning('Hugging Face request failed: %s', type(exc).__name__)
        raise ProviderUnavailable('request failed') from exc

    if response.status_code != 200:
        # Log the status only. The body can echo the user's text back.
        logger.warning('Hugging Face returned HTTP %s', response.status_code)
        raise ProviderUnavailable(f'HTTP {response.status_code}')

    try:
        result = response.json()
        summary = result[0]['summary_text'].strip()
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        logger.warning('Unexpected response shape from Hugging Face')
        raise ProviderUnavailable('bad response') from exc

    if not summary:
        raise ProviderUnavailable('empty summary')
    return summary
