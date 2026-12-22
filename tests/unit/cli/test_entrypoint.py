import pytest

from tgl.cli.commands import entrypoint


class TestExhaustedQuota:
    def test_prints_reset_time_without_traceback(self, config, toggl_answers, caplog):
        toggl_answers(402, {"X-Toggl-Quota-Remaining": "0", "X-Toggl-Quota-Resets-In": "1400"})

        with pytest.raises(SystemExit) as exc_info:
            entrypoint(["workspaces", "ls"], obj={"config": config})

        assert exc_info.value.code == 10
        assert caplog.messages == ["Toggl's hourly request quota is used up. It resets in 23 minutes 20 seconds."]

    @pytest.mark.parametrize("reset_header", ({}, {"X-Toggl-Quota-Resets-In": "0"}))
    def test_leaves_out_reset_time_when_there_is_none_to_wait_for(self, config, toggl_answers, caplog, reset_header):
        toggl_answers(402, {"X-Toggl-Quota-Remaining": "0", **reset_header})

        with pytest.raises(SystemExit):
            entrypoint(["workspaces", "ls"], obj={"config": config})

        assert caplog.messages == ["Toggl's hourly request quota is used up."]
