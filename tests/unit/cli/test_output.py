import errno
import io
import logging

import pytest


class TestVerbosity:
    def test_verbose_prints_info_messages(self, run, toggl_answers):
        toggl_answers(200, body="[]")

        _, _, stderr = run("--verbose", "workspaces", "ls")

        assert "INFO: Sending GET" in stderr
        assert "DEBUG" not in stderr

    @pytest.mark.parametrize("flags", (["--debug"], ["--verbose", "--debug"]))
    def test_debug_also_prints_debug_messages(self, run, toggl_answers, flags):
        toggl_answers(200, body="[]")

        _, _, stderr = run(*flags, "workspaces", "ls")

        assert "INFO: Sending GET" in stderr
        assert "DEBUG: Response 200" in stderr

    def test_without_flag_prints_warnings_but_no_requests(self, run, toggl_answers):
        toggl_answers(200, body='[{"id": 1, "name": "twin"}, {"id": 2, "name": "twin"}]')

        _, _, stderr = run("projects", "--workspace", "twin", "ls")

        assert "WARNING: When fetching entity for parameter" in stderr
        assert "Sending GET" not in stderr

    def test_repeated_calls_do_not_repeat_messages(self, run, toggl_answers):
        toggl_answers(500)

        run("workspaces", "ls")
        _, _, stderr = run("workspaces", "ls")

        assert stderr == "ERROR: Toggl's API is currently unavailable!\n"


@pytest.fixture
def log_file(config, tmp_path, monkeypatch):
    path = tmp_path / "tgl.log"
    monkeypatch.setattr(config, "file_logging", True)
    monkeypatch.setattr(config, "file_logging_path", str(path))
    return path


class TestFileLogging:
    def test_writes_messages_to_configured_file(self, run, toggl_answers, log_file):
        toggl_answers(500)

        _, _, stderr = run("workspaces", "ls")

        log = log_file.read_text()
        assert "tgl.utils - INFO - Sending GET" in log
        assert "tgl.cli.commands - ERROR - Toggl's API is currently unavailable!" in log
        assert stderr == "ERROR: Toggl's API is currently unavailable!\n"

    def test_writes_characters_that_cannot_be_encoded(self, run, log_file):
        run("users", "signup", "-e", "Łukasz\udcff", "-p", "secret", "-t", "utc")

        assert "Supplied email 'Łukasz\\udcff' is not valid email!" in log_file.read_text(encoding="utf-8")


TOKEN = "1971800d4d82861d8f2c1651fea4d212"


class TestCredentials:
    @pytest.mark.parametrize("flags", ([], ["--verbose"], ["--debug"]))
    def test_token_in_response_is_masked(self, run, toggl_answers, log_file, flags):
        toggl_answers(200, body=f'[{{"id": 1, "name": "Acme", "api_token": "{TOKEN}"}}]')

        _, _, stderr = run(*flags, "workspaces", "ls")

        log = log_file.read_text()
        assert "'name': 'Acme'" in log
        assert TOKEN not in log
        assert TOKEN not in stderr

    @pytest.mark.parametrize("status_code", (400, 403))
    def test_token_in_error_is_masked(self, run, toggl_answers, log_file, status_code):
        toggl_answers(status_code, body=f'{{"api_token": "{TOKEN}", "error": "broken"}}')

        _, _, stderr = run("--debug", "workspaces", "ls")

        assert "broken" in stderr
        assert TOKEN not in log_file.read_text()
        assert TOKEN not in stderr

    @pytest.mark.parametrize(
        "body", (f'{{"api_token": "{TOKEN}', f'{{"detail": "{{\\"api_token\\": \\"{TOKEN}\\"}}"}}')
    )
    def test_token_in_broken_or_nested_json_is_masked(self, run, toggl_answers, body):
        toggl_answers(400, body=body)

        _, _, stderr = run("--debug", "workspaces", "ls")

        assert "api_token" in stderr
        assert TOKEN not in stderr

    @pytest.mark.parametrize("flag", ("--no-header", "--debug"))
    @pytest.mark.parametrize(
        "line",
        (f"api_token = {TOKEN}", f"[auth]\nTOGGL_API_TOKEN {TOKEN}", f"[auth]\n{TOKEN}", f'api_token = "{TOKEN}'),
    )
    def test_unreadable_config_is_reported_without_its_content(self, run, tmp_path, flag, line):
        config_file = tmp_path / "tglrc"
        config_file.write_text(line)

        exit_code, _, stderr = run(flag, "--config", str(config_file), "workspaces", "ls", config=None)

        assert exit_code == 1
        assert f"ERROR: Config file '{config_file}' is not valid, check line {len(line.splitlines())}." in stderr
        assert TOKEN not in stderr

    def test_token_is_not_printed_when_log_file_cannot_be_written(self, run, toggl_answers, log_file, monkeypatch):
        def fail(_):
            raise OSError(errno.ENOSPC, "No space left on device")

        toggl_answers(200, body=f'[{{"id": 1, "name": "Acme", "api_token": "{TOKEN}"}}]')
        with monkeypatch.context() as patch:
            patch.setattr(logging.FileHandler, "flush", fail)
            _, stdout, stderr = run("workspaces", "get", "Acme")

        assert "Acme" in stdout
        assert stderr == ""

    def test_message_password_is_not_mistaken_for_a_password(self, run, toggl_answers):
        toggl_answers(400, body="password: must have at least 8 characters")

        _, _, stderr = run("workspaces", "ls")

        assert "password: must have at least 8 characters" in stderr

    def test_password_in_signup_is_masked(self, run, toggl_answers, log_file):
        toggl_answers(400, body="signup refused")

        _, _, stderr = run("--debug", "users", "signup", "-e", "jane@example.org", "-p", 'pa"ss, word}', "-t", "utc")

        log = log_file.read_text()
        assert "jane@example.org" in log
        assert "word}" not in log
        assert "word}" not in stderr


class TestQuiet:
    @pytest.mark.parametrize("flags", (["--quiet"], ["--quiet", "--verbose"], ["--quiet", "--debug"]))
    def test_failed_request_prints_nothing(self, run, toggl_answers, flags):
        toggl_answers(404)

        assert run(*flags, "workspaces", "ls") == (44, "", "")

    def test_failed_request_is_still_logged_to_file(self, run, toggl_answers, log_file):
        toggl_answers(404)

        assert run("--quiet", "workspaces", "ls") == (44, "", "")
        assert "ERROR - Requested resource not found." in log_file.read_text()

    @pytest.mark.parametrize(
        "args",
        (
            ["projects", "--workspace", "unknown", "ls"],
            ["unknown-command"],
            ["--unknown-option"],
            ["--unknown-option", "workspaces", "ls"],
            [],
        ),
    )
    def test_usage_error_prints_nothing(self, run, toggl_answers, args):
        toggl_answers(200, body="[]")

        assert run("--quiet", *args) == (2, "", "")

    def test_unreadable_config_prints_nothing(self, run, tmp_path):
        config_file = tmp_path / "tglrc"
        config_file.write_text("no section")

        assert run("--quiet", "--config", str(config_file), "workspaces", "ls", config=None) == (1, "", "")

    def test_only_question_is_printed_when_user_declines(self, run, monkeypatch):
        monkeypatch.setattr("sys.stdin", io.StringIO("n\n"))

        exit_code, stdout, stderr = run("--quiet", "clients", "rm", "Acme")

        assert exit_code == 1
        assert "Are you sure" in stdout
        assert stderr == ""

    def test_next_call_prints_again(self, run, toggl_answers):
        toggl_answers(200, body="[]")

        run("--quiet", "workspaces", "ls")

        assert run("workspaces", "ls") == (0, "No entries were found!\n", "")
