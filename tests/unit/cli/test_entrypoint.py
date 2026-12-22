import pytest


class TestExhaustedQuota:
    def test_prints_reset_time_once_without_traceback(self, run, toggl_answers):
        toggl_answers(402, {"X-Toggl-Quota-Remaining": "0", "X-Toggl-Quota-Resets-In": "1400"})

        exit_code, _, stderr = run("workspaces", "ls")

        assert exit_code == 10
        assert stderr == "ERROR: Toggl's hourly request quota is used up. It resets in 23 minutes 20 seconds.\n"

    @pytest.mark.parametrize("reset_header", ({}, {"X-Toggl-Quota-Resets-In": "0"}))
    def test_leaves_out_reset_time_when_there_is_none_to_wait_for(self, run, toggl_answers, reset_header):
        toggl_answers(402, {"X-Toggl-Quota-Remaining": "0", **reset_header})

        _, _, stderr = run("workspaces", "ls")

        assert stderr == "ERROR: Toggl's hourly request quota is used up.\n"
