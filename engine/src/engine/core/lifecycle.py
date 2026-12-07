import logging
import os
import sys
import threading

logger = logging.getLogger(__name__)


def exit_when_stdin_closes() -> None:
    """Exit the engine when the parent process goes away.

    The desktop shell keeps a pipe open on our stdin. If the shell exits or
    crashes, the OS closes that pipe, the read below returns EOF, and we shut
    down instead of lingering as an orphan holding the port. Works the same on
    macOS, Linux and Windows.
    """

    def _watch() -> None:
        try:
            while sys.stdin.buffer.read(1024):
                pass
        except (OSError, ValueError):
            pass
        logger.info("stdin closed (parent exited); shutting down")
        os._exit(0)

    threading.Thread(target=_watch, name="parent-watchdog", daemon=True).start()
