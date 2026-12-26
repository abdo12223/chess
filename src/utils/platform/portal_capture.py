"""Wayland screen capture through the XDG Desktop Portal and PipeWire.

Wayland deliberately blocks direct screen reads. The supported way for a
normal desktop app to capture the screen is the ``org.freedesktop.portal``
ScreenCast interface: it asks the user to share a monitor, returns a PipeWire
node, and GStreamer reads frames from it.

The backend is intentionally optional. It is only selected when ``jeepney`` is
installed and GStreamer has the ``pipewiresrc`` element. If anything is
missing, the platform factory keeps using demo mode instead of failing to
start.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import numpy as np

from src.utils.platform.base import CaptureError

logger = logging.getLogger(__name__)

_PORTAL_BUS = "org.freedesktop.portal.Desktop"
_PORTAL_PATH = "/org/freedesktop/portal/desktop"
_SCREENCAST_IFACE = "org.freedesktop.portal.ScreenCast"
_REQUEST_IFACE = "org.freedesktop.portal.Request"
_SESSION_IFACE = "org.freedesktop.portal.Session"

_SOURCE_MONITOR = 1
_CURSOR_HIDDEN = 1
_PERSIST_INDEFINITELY = 2


def _variant_value(value):
    """Unwrap a jeepney ``a{sv}`` value ``(signature, value)`` if needed."""
    if isinstance(value, tuple) and len(value) == 2 and isinstance(value[0], str):
        return value[1]
    return value


def _unwrap_map(values):
    if not isinstance(values, dict):
        return {}
    return {key: _variant_value(value) for key, value in values.items()}


def _parse_streams(results) -> tuple[int, tuple[int, int], tuple[int, int]] | None:
    """Extract node id, size and position from a Start response.

    jeepney represents ``a(ua{sv})`` as ``('a(ua{sv})', [(node, props), ...])``.
    Accept both that wrapped form and a plain list so the parser is easy to
    test without a display server.
    """
    streams = _variant_value(results.get("streams")) if isinstance(results, dict) else None
    if not streams:
        return None

    entry = streams[0]
    if not isinstance(entry, (list, tuple)) or len(entry) != 2:
        return None
    node, props = entry
    props = _unwrap_map(props)
    size = _variant_value(props.get("size", (0, 0))) or (0, 0)
    position = _variant_value(props.get("position", (0, 0))) or (0, 0)
    try:
        return (
            int(node),
            (int(size[0]), int(size[1])),
            (int(position[0]), int(position[1])),
        )
    except (TypeError, ValueError, IndexError):
        return None


class PortalCapture:
    """Capture the screen through xdg-desktop-portal + PipeWire.

    The first capture starts a ScreenCast session and may show the desktop's
    "share your screen" dialog. The selected monitor is kept for the rest of
    the session; each frame is read by a short-lived ``gst-launch-1.0``
    process.
    """

    name = "portal"

    _gst_checked = False
    _gst_available = False

    def __init__(self, restore_token_path: str | Path | None = None) -> None:
        self._conn = None
        self._session: str | None = None
        self._node: int | None = None
        self._stream_size: tuple[int, int] | None = None
        self._stream_position = (0, 0)
        self._restore_token_path = (
            Path(restore_token_path) if restore_token_path is not None else None
        )
        self._failed = False
        self._closed = False

    # ------------------------------------------------------------- availability
    @classmethod
    def is_available(cls) -> bool:
        """Return True when this backend can be used on this machine."""
        if not sys.platform.startswith("linux"):
            return False
        if shutil.which("gst-launch-1.0") is None:
            logger.warning("PortalCapture unavailable: gst-launch-1.0 not found on PATH")
            return False
        try:
            import jeepney  # noqa: F401
        except Exception as exc:
            logger.warning("PortalCapture unavailable: jeepney import failed (%s)", exc)
            return False
        if not cls._gst_checked:
            cls._gst_checked = True
            inspector = shutil.which("gst-inspect-1.0")
            if inspector is not None:
                try:
                    result = subprocess.run(
                        [inspector, "pipewiresrc"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=15,
                        check=False,
                    )
                    cls._gst_available = result.returncode == 0
                    if not cls._gst_available:
                        logger.warning(
                            "PortalCapture unavailable: GStreamer pipewiresrc plugin not found"
                        )
                except subprocess.TimeoutExpired:
                    logger.warning(
                        "gst-inspect-1.0 timed out; assuming pipewiresrc is available"
                    )
                    cls._gst_available = True
                except (OSError, subprocess.SubprocessError) as exc:
                    logger.warning("PortalCapture unavailable: gst-inspect-1.0 failed (%s)", exc)
                    cls._gst_available = False
            else:
                # No inspector; let gst-launch report a missing plugin later.
                cls._gst_available = True
        return cls._gst_available

    # -------------------------------------------------------------- capture API
    def monitors(self) -> list[dict]:
        # The portal asks the user which monitor to share; the calibration
        # window does not need an mss-style monitor list to draw its overlay.
        return []

    def capture(self, rect: tuple[int, int, int, int]) -> np.ndarray:
        left, top, width, height = (int(value) for value in rect)
        if width <= 0 or height <= 0:
            raise CaptureError("capture rectangle must have a positive size")
        if self._failed:
            raise CaptureError(self._failure_message)
        if self._closed:
            raise CaptureError("the Wayland capture backend is closed")

        self._ensure_session()
        frame = self._grab_frame()
        return self._crop(frame, left, top, width, height)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        session = self._session
        if session and self._conn is not None:
            try:
                from jeepney import DBusAddress, new_method_call

                address = DBusAddress(
                    session,
                    bus_name=_PORTAL_BUS,
                    interface=_SESSION_IFACE,
                )
                self._conn.send_and_get_reply(
                    new_method_call(address, "Close", "", ()), timeout=2
                )
            except Exception:
                logger.debug("Could not close the portal session", exc_info=True)
        self._session = None
        self._node = None
        self._stream_size = None
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                logger.debug("Could not close the portal connection", exc_info=True)
            self._conn = None

    # -------------------------------------------------------------- portal setup
    @property
    def _failure_message(self) -> str:
        return (
            "Screen sharing was cancelled or failed. Press Start and allow "
            "Chess Assistant to share the monitor with the board."
        )

    def _ensure_session(self) -> None:
        if self._session is not None:
            return
        try:
            from jeepney.io.blocking import open_dbus_connection
        except Exception as exc:  # pragma: no cover - dependency issue
            raise CaptureError(
                "Wayland screen capture needs the 'jeepney' package. "
                "Install it with: pip install jeepney"
            ) from exc

        try:
            self._conn = open_dbus_connection(bus="SESSION", enable_fds=True)
            self._create_session()
            self._select_sources()
            self._start_session()
        except CaptureError:
            self._failed = True
            self.close()
            raise
        except Exception as exc:  # noqa: BLE001 - surface the portal error to the UI
            self._failed = True
            self.close()
            raise CaptureError(
                f"Could not start the Wayland screen-share session: {exc}"
            ) from exc

    def _request_handle(self, method: str, signature: str, body, timeout: float):
        from jeepney import MatchRule, new_method_call, DBusAddress

        token = "chess" + uuid.uuid4().hex[:12]
        base = self._conn.unique_name.lstrip(":").replace(".", "_")
        request_path = f"{_PORTAL_PATH}/request/{base}/{token}"

        args = list(body)
        if args and isinstance(args[-1], dict):
            args[-1] = dict(args[-1])
            args[-1]["handle_token"] = ("s", token)

        address = DBusAddress(
            _PORTAL_PATH, bus_name=_PORTAL_BUS, interface=_SCREENCAST_IFACE
        )
        message = new_method_call(address, method, signature, tuple(args))
        rule = MatchRule(
            type="signal",
            interface=_REQUEST_IFACE,
            path=request_path,
            member="Response",
        )
        with self._conn.filter(rule) as queue:
            reply = self._conn.send_and_get_reply(message, timeout=10)
            handle = reply.body[0] if reply.body else None
            if handle and handle != request_path:
                # The portal is allowed to use a different request path. Subscribe
                # to the real one before waiting, in case it has not answered yet.
                logger.debug(
                    "Portal returned request path %r (expected %r)",
                    handle,
                    request_path,
                )
                actual_rule = MatchRule(
                    type="signal",
                    interface=_REQUEST_IFACE,
                    path=handle,
                    member="Response",
                )
                with self._conn.filter(actual_rule) as actual_queue:
                    response = self._conn.recv_until_filtered(
                        actual_queue, timeout=timeout
                    )
            else:
                response = self._conn.recv_until_filtered(queue, timeout=timeout)
        status, results = response.body
        if status != 0:
            raise CaptureError(self._failure_message)
        return _unwrap_map(results)

    def _create_session(self) -> None:
        results = self._request_handle(
            "CreateSession",
            "a{sv}",
            (
                {
                    "session_handle_token": (
                        "s",
                        "chess" + uuid.uuid4().hex[:12],
                    ),
                },
            ),
            timeout=15,
        )
        session = _variant_value(results.get("session_handle"))
        if not session:
            raise CaptureError("The portal did not return a session handle.")
        self._session = str(session)

    def _select_sources(self) -> None:
        base_options = {
            "types": ("u", _SOURCE_MONITOR),
            "multiple": ("b", False),
            "cursor_mode": ("u", _CURSOR_HIDDEN),
        }
        token = self._load_restore_token()
        options = dict(base_options)
        if token:
            options["restore_token"] = ("s", token)
            options["persist_mode"] = ("u", _PERSIST_INDEFINITELY)
        try:
            self._request_handle(
                "SelectSources",
                "oa{sv}",
                (self._session, options),
                timeout=120,
            )
        except Exception:
            if options == base_options:
                raise
            # A stale restore token, or an older portal without persistence,
            # must not block the user from sharing the screen again.
            logger.info("Retrying screen sharing without the stored restore token")
            self._request_handle(
                "SelectSources",
                "oa{sv}",
                (self._session, base_options),
                timeout=120,
            )

    def _start_session(self) -> None:
        results = self._request_handle(
            "Start",
            "osa{sv}",
            (self._session, "", {}),
            timeout=120,
        )
        parsed = _parse_streams(results)
        if parsed is None:
            raise CaptureError("The portal returned no screen stream.")
        node, size, position = parsed
        if size[0] <= 0 or size[1] <= 0:
            raise CaptureError("The portal returned a stream with an invalid size.")
        self._node = node
        self._stream_size = size
        self._stream_position = position
        restore_token = _variant_value(results.get("restore_token"))
        if restore_token:
            self._save_restore_token(str(restore_token))

    # ------------------------------------------------------------- restore token
    def _load_restore_token(self) -> str | None:
        if self._restore_token_path is None:
            return None
        try:
            token = self._restore_token_path.read_text(encoding="utf-8").strip()
        except OSError:
            return None
        return token or None

    def _save_restore_token(self, token: str) -> None:
        if self._restore_token_path is None:
            return
        try:
            self._restore_token_path.parent.mkdir(parents=True, exist_ok=True)
            self._restore_token_path.write_text(token + "\n", encoding="utf-8")
        except OSError:
            logger.debug("Could not store the portal restore token", exc_info=True)

    # ---------------------------------------------------------------- frames
    def _open_pipewire(self) -> int:
        from jeepney import DBusAddress, new_method_call

        address = DBusAddress(
            _PORTAL_PATH, bus_name=_PORTAL_BUS, interface=_SCREENCAST_IFACE
        )
        message = new_method_call(
            address, "OpenPipeWireRemote", "oa{sv}", (self._session, {})
        )
        reply = self._conn.send_and_get_reply(message, timeout=10)
        if not reply.body:
            raise CaptureError("The portal did not return a PipeWire descriptor.")
        return reply.body[0].to_raw_fd()

    def _grab_frame(self) -> np.ndarray:
        if self._node is None or self._stream_size is None:
            raise CaptureError("The portal stream is not ready.")

        gst = shutil.which("gst-launch-1.0")
        if gst is None:
            raise CaptureError(
                "Wayland screen capture needs GStreamer (gst-launch-1.0)."
            )

        fd = self._open_pipewire()
        handle, raw_path = tempfile.mkstemp(prefix="chess_portal_", suffix=".raw")
        os.close(handle)
        try:
            command = [
                gst,
                "-q",
                "pipewiresrc",
                f"fd={fd}",
                f"path={self._node}",
                "num-buffers=1",
                "!",
                "videoconvert",
                "!",
                "video/x-raw,format=BGR",
                "!",
                "filesink",
                f"location={raw_path}",
            ]
            try:
                result = subprocess.run(
                    command,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    timeout=15,
                    pass_fds=(fd,),
                    check=False,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                raise CaptureError(f"Could not read the portal stream: {exc}") from exc
            if result.returncode != 0:
                detail = result.stderr.decode("utf-8", errors="replace").strip()
                raise CaptureError(
                    "GStreamer could not read the Wayland stream"
                    + (f": {detail}" if detail else ".")
                )

            data = np.fromfile(raw_path, dtype=np.uint8)
            if data.size == 0:
                raise CaptureError("The portal returned an empty frame.")
            width, height = self._stream_size
            stride = data.size // height
            if stride < width * 3:
                raise CaptureError(
                    f"Unexpected portal frame size {data.size} for {width}x{height}."
                )
            rows = data.reshape(height, stride)[:, : width * 3]
            return np.ascontiguousarray(rows.reshape(height, width, 3))
        finally:
            try:
                os.unlink(raw_path)
            except OSError:
                pass
            try:
                os.close(fd)
            except OSError:
                pass

    def _crop(
        self, frame: np.ndarray, left: int, top: int, width: int, height: int
    ) -> np.ndarray:
        origin_x, origin_y = self._stream_position
        frame_height, frame_width = frame.shape[:2]
        x = left - origin_x
        y = top - origin_y
        if x < 0 or y < 0 or x + width > frame_width or y + height > frame_height:
            raise CaptureError(
                "The calibrated board is outside the shared monitor. "
                "Share the monitor that contains the chessboard."
            )
        return np.ascontiguousarray(frame[y : y + height, x : x + width])
