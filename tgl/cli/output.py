"""What a CLI call prints and logs, and which parts of it stay secret."""

import logging
import re
from contextlib import contextmanager

import click

# All modules log below this name.
logger = logging.getLogger("tgl")

# --quiet needs a handler that prints nothing: without any handler, Python prints warnings and errors to stderr itself.
SILENT = logging.CRITICAL + 1

# Finds the value behind the quoted key in printed dicts and JSON, including truncated JSON and JSON inside a string.
_CREDENTIAL = re.compile(
    r"""
    (?P<key> (?:api_token|\bpassword) \\*["'] \s*:\s* )
    (?P<value> '(?:\\.|[^'\\])*' | "(?:\\.|[^"\\])*" | [\\"']*[^\s,}\\"']+ )
    """,
    re.VERBOSE | re.DOTALL,
)


def mask_credentials(text):  # type: (str) -> str
    return _CREDENTIAL.sub(r"\g<key>***", text)


class _MaskingFormatter(logging.Formatter):
    """Masks the finished text, so that credentials in error messages and tracebacks are covered as well."""

    def format(self, record):
        return mask_credentials(super().format(record))


def stderr_level(quiet, verbose, debug):  # type: (bool, bool, bool) -> int
    if quiet:
        return SILENT

    if debug:
        return logging.DEBUG

    return logging.INFO if verbose else logging.WARNING


def start_logging(level):  # type: (int) -> None
    """
    Start logging to stderr for one CLI call, 'log_to_file' can then add a file. Handlers of an earlier call in the same
    process are removed, otherwise every message would be printed once per call.
    """
    # When a message cannot be written, logging would print it unformatted to stderr, and so unmasked.
    logging.raiseExceptions = False

    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    logger.setLevel(logging.DEBUG)
    _add_handler(logging.StreamHandler(), level, "%(levelname)s: %(message)s")


def log_to_file(path):  # type: (str) -> None
    handler = logging.FileHandler(path, encoding="utf-8", errors="backslashreplace")
    _add_handler(handler, logging.DEBUG, "%(asctime)s - %(name)s - %(levelname)s - %(message)s")


def _add_handler(handler, level, message_format):  # type: (logging.Handler, int, str) -> None
    handler.setLevel(level)
    handler.setFormatter(_MaskingFormatter(message_format))
    logger.addHandler(handler)


@contextmanager
def silenced(active):  # type: (bool) -> typing.Iterator[None]
    """
    Keep results, usage errors and "Aborted!" from being printed. Prompts stay visible, because they need an answer:
    Click prints them through a reference of its own, in click.termui.
    """
    modules = (click, click.core, click.exceptions) if active else ()
    originals = [module.echo for module in modules]
    for module in modules:
        setattr(module, "echo", lambda *args, **kwargs: None)

    try:
        yield
    finally:
        for module, original in zip(modules, originals):
            setattr(module, "echo", original)
