"""Unit tests for the Wayland portal/PipeWire capture helper.

These tests do not touch D-Bus, PipeWire or GStreamer. They exercise the pure
parsing, cropping and availability helpers so the fragile portal path is
covered without needing an interactive screen-share dialog.
"""

from __future__ import annotations

import numpy as np
import pytest

from src.utils.platform.base import CaptureError
from src.utils.platform.portal_capture import PortalCapture, _parse_streams


def _stream(node: int, size, position) -> dict:
    """Build a Start response shaped like jeepney's ``a{sv}`` output."""
    return {
        "streams": (
            "a(ua{sv})",
            [
                (
                    node,
                    {
                        "size": ("(ii)", size),
                        "position": ("(ii)", position),
                        "source_type": ("u", 1),
                    },
                )
            ],
        )
    }


def test_parse_streams_reads_wrapped_jeepney_response():
    results = _stream(86, (1920, 1080), (0, 0))
    assert _parse_streams(results) == (86, (1920, 1080), (0, 0))


def test_parse_streams_accepts_plain_list():
    results = {"streams": [(7, {"size": (800, 600), "position": (10, 20)})]}
    assert _parse_streams(results) == (7, (800, 600), (10, 20))


def test_parse_streams_defaults_missing_position():
    results = {"streams": [(3, {"size": ("(ii)", (640, 480))})]}
    assert _parse_streams(results) == (3, (640, 480), (0, 0))


@pytest.mark.parametrize(
    "results",
    [
        None,
        {},
        {"streams": None},
        {"streams": []},
        {"streams": [("only-one",)]},
        {"streams": [("node", {"size": ("(ii)", (0,))})]},
    ],
)
def test_parse_streams_returns_none_for_bad_input(results):
    assert _parse_streams(results) is None


def test_monitors_is_empty_because_portal_asks_the_user():
    assert PortalCapture().monitors() == []


def test_crop_extracts_the_requested_rectangle():
    frame = np.arange(10 * 12 * 3, dtype=np.uint8).reshape(10, 12, 3)
    capture = PortalCapture()
    capture._stream_position = (0, 0)

    cropped = capture._crop(frame, 2, 3, 4, 5)

    assert cropped.shape == (5, 4, 3)
    assert np.array_equal(cropped, frame[3:8, 2:6])


def test_crop_respects_stream_position_offset():
    frame = np.zeros((20, 20, 3), dtype=np.uint8)
    frame[0, 2] = 255
    capture = PortalCapture()
    capture._stream_position = (5, 5)

    # Global (7, 5) is frame-local (2, 0).
    cropped = capture._crop(frame, 7, 5, 1, 1)

    assert cropped[0, 0].tolist() == [255, 255, 255]


def test_crop_rejects_rectangle_outside_the_stream():
    frame = np.zeros((10, 10, 3), dtype=np.uint8)
    capture = PortalCapture()
    capture._stream_position = (0, 0)

    with pytest.raises(CaptureError):
        capture._crop(frame, 8, 8, 4, 4)


def test_capture_requires_positive_size():
    capture = PortalCapture()
    with pytest.raises(CaptureError):
        capture.capture((0, 0, 0, 10))


def test_is_available_returns_a_bool():
    assert isinstance(PortalCapture.is_available(), bool)


def test_restore_token_round_trip(tmp_path):
    path = tmp_path / "portal_restore_token"
    capture = PortalCapture(restore_token_path=path)

    assert capture._load_restore_token() is None
    capture._save_restore_token("token-123")
    assert capture._load_restore_token() == "token-123"


def test_restore_token_absent_path_is_safe():
    capture = PortalCapture()
    assert capture._load_restore_token() is None
    capture._save_restore_token("ignored")  # must not raise
