import pytest

from tgl import exceptions, utils


class TestPaymentRequired:
    def test_exhausted_quota_carries_seconds_until_reset(self, config, toggl_answers):
        toggl_answers(402, {"X-Toggl-Quota-Remaining": "0", "X-Toggl-Quota-Resets-In": "1400"})

        with pytest.raises(exceptions.TogglQuotaExceededException) as exc_info:
            utils.toggl("/me", "get", config=config)

        assert exc_info.value.seconds_until_reset == 1400

    @pytest.mark.parametrize("reset_header", ({}, {"X-Toggl-Quota-Resets-In": "soon"}))
    def test_exhausted_quota_without_usable_reset_time(self, config, toggl_answers, reset_header):
        toggl_answers(402, {"X-Toggl-Quota-Remaining": "0", **reset_header})

        with pytest.raises(exceptions.TogglQuotaExceededException) as exc_info:
            utils.toggl("/me", "get", config=config)

        assert exc_info.value.seconds_until_reset is None

    def test_exhausted_quota_is_not_retried(self, config, toggl_answers):
        config.retries = 3
        get = toggl_answers(402, {"X-Toggl-Quota-Remaining": "0", "X-Toggl-Quota-Resets-In": "1400"})

        with pytest.raises(exceptions.TogglQuotaExceededException):
            utils.toggl("/me", "get", config=config)

        assert get.call_count == 1

    @pytest.mark.parametrize(
        "headers",
        (
            {},
            {"X-Toggl-Quota-Remaining": "12", "X-Toggl-Quota-Resets-In": "1400"},
            {"X-Toggl-Quota-Resets-In": "1400"},
            {"X-Toggl-Quota-Remaining": ""},
        ),
    )
    def test_any_other_402_is_premium(self, config, toggl_answers, headers):
        toggl_answers(402, headers)

        with pytest.raises(exceptions.TogglPremiumException):
            utils.toggl("/me", "get", config=config)
