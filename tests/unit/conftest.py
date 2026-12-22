import pytest
import requests

from .. import helpers


@pytest.fixture
def config():
    config = helpers.get_config()
    config.api_token = "token"
    return config


@pytest.fixture
def toggl_answers(mocker):
    """Let Toggl answer every GET and POST request with the given status, headers and body, without network access."""

    def answer(status_code, headers=None, body=""):
        response = requests.Response()
        response.status_code = status_code
        response.headers.update(headers or {})
        response._content = body.encode()
        mocker.patch("requests.post", return_value=response)
        return mocker.patch("requests.get", return_value=response)

    return answer
