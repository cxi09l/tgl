import logging

import pytest

from tgl.cli.commands import entrypoint


@pytest.fixture
def restore_logging(monkeypatch):
    """A CLI call sets up logging for the whole process, undo that after the test."""
    logger = logging.getLogger("tgl")
    level = logger.level
    monkeypatch.setattr(logging, "raiseExceptions", logging.raiseExceptions)
    monkeypatch.setattr(logger, "handlers", [])

    yield
    logger.setLevel(level)


@pytest.fixture
def run(config, capsys, restore_logging):
    """
    Run a CLI call and return its exit code, stdout and stderr. With 'config=None', tgl loads the config file itself.
    """

    def _run(*args, config=config):
        with pytest.raises(SystemExit) as exc_info:
            entrypoint(args, obj={"config": config})

        captured = capsys.readouterr()
        return exc_info.value.code, captured.out, captured.err

    return _run
