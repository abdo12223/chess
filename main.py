"""Entry point for the Chess Assistant desktop application."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


def _reexec_outside_flatpak() -> None:
    """If started from a Flatpak terminal (e.g. VS Code Flatpak), re-run on the host.

    Flatpak sandboxes hide host libraries such as ``libxcb-cursor`` and
    GStreamer's ``pipewiresrc``, which breaks XWayland and Wayland screen
    capture. Re-launching via ``flatpak-spawn --host`` lets plain
    ``python main.py`` work from both VS Code and the system terminal.
    """
    if not sys.platform.startswith("linux"):
        return
    if os.environ.get("CHESS_ASSISTANT_HOST_REEXEC") == "1":
        return
    if not (os.path.exists("/.flatpak-info") or os.environ.get("FLATPAK_ID")):
        return

    spawner = shutil.which("flatpak-spawn")
    if spawner is None:
        return

    cmd = [
        spawner,
        "--host",
        f"--directory={os.getcwd()}",
        "--env=CHESS_ASSISTANT_HOST_REEXEC=1",
    ]
    for var in ("QT_QPA_PLATFORM", "VIRTUAL_ENV"):
        if os.environ.get(var):
            cmd.append(f"--env={var}={os.environ[var]}")
    cmd.extend([sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]])

    try:
        os.execv(spawner, cmd)
    except OSError:
        # Fall back to running directly if host spawning is disallowed.
        return


def main() -> int:
    _reexec_outside_flatpak()
    from src.app import run

    return run()


if __name__ == "__main__":
    raise SystemExit(main())
