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
    """Let Toggl answer every GET request with the given status and headers, without network access."""

    def answer(status_code, headers):
        response = requests.Response()
        response.status_code = status_code
        response.headers.update(headers)
        return mocker.patch("requests.get", return_value=response)

    return answer
