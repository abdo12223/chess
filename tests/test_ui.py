import os

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QGuiApplication, QImage

from src import app as app_module
from src.core.types import MoveSuggestion
from src.ui.calibrator import CalibrationWindow
from src.ui.control_panel import ControlPanel
from src.ui.overlay import OverlayWindow
from src.utils.platform.overlay import NoopOverlayBackend
from src.vision.geometry import BoardGeometry


def test_prefer_xwayland_selects_xcb_on_wayland(monkeypatch):
    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setattr(app_module, "_xwayland_available", lambda: True)

    app_module._prefer_xwayland()

    assert os.environ["QT_QPA_PLATFORM"] == "xcb"


def test_prefer_xwayland_keeps_native_wayland_when_probe_fails(monkeypatch):
    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setattr(app_module, "_xwayland_available", lambda: False)

    app_module._prefer_xwayland()

    assert "QT_QPA_PLATFORM" not in os.environ


def test_control_panel_constructs_and_updates(qtbot):
    panel = ControlPanel()
    qtbot.addWidget(panel)

    panel.set_state("watching", "Watching the board")
    panel.set_calibrated(True)
    panel.set_started(True)
    panel.set_fen("8/8/8/8/8/8/8/8 w - - 0 1")
    panel.set_suggestions([MoveSuggestion(1, "e2e4", "e4", 30, None, ["e2e4"], 12)])

    assert panel.start_button.text() == "Stop"
    assert panel.start_button.isEnabled()
    assert panel.fen_edit.text().endswith("w - - 0 1")


def test_always_on_top_flag_tracks_setting(qtbot):
    panel = ControlPanel()
    qtbot.addWidget(panel)

    panel.set_always_on_top(True)
    assert panel.windowFlags() & Qt.WindowType.WindowStaysOnTopHint

    panel.set_always_on_top(False)
    assert not (panel.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)


def test_disallowed_capture_hide_keeps_overlay_visible(qtbot):
    overlay = OverlayWindow(NoopOverlayBackend())
    qtbot.addWidget(overlay)
    overlay.show()
    assert overlay.isVisible()

    overlay.set_capture_restore_allowed(False)
    overlay.hide_for_capture()
    assert overlay.isVisible()


def test_cancelled_capture_restore_keeps_overlay_hidden(qtbot):
    overlay = OverlayWindow(NoopOverlayBackend())
    qtbot.addWidget(overlay)
    overlay.show()
    assert overlay.isVisible()

    overlay.hide_for_capture()
    assert not overlay.isVisible()

    overlay.cancel_capture_restore()
    overlay.show_after_capture()
    assert not overlay.isVisible()


def test_overlay_paints_suggestions(qtbot):
    overlay = OverlayWindow(NoopOverlayBackend())
    qtbot.addWidget(overlay)
    overlay.resize(400, 400)
    overlay.set_board_geometry(
        BoardGeometry(
            logical_rect=QRectF(0, 0, 400, 400),
            physical_rect=(0, 0, 400, 400),
            orientation="white",
        )
    )
    overlay.set_suggestions([MoveSuggestion(1, "e2e4", "e4", 30, None, ["e2e4"], 12)])
    overlay.show()

    image = QImage(400, 400, QImage.Format.Format_ARGB32)
    image.fill(0)
    overlay.render(image)

    # e2 center in a white-oriented 400px board is (225, 325).
    assert image.pixelColor(225, 325).alpha() > 0
    assert image.pixelColor(10, 10).alpha() == 0


def test_overlay_covers_screen_and_offsets_board_drawing(qtbot):
    screen = QGuiApplication.primaryScreen()
    overlay = OverlayWindow(NoopOverlayBackend())
    qtbot.addWidget(overlay)

    overlay.set_board_geometry(
        BoardGeometry(
            logical_rect=QRectF(100, 100, 400, 400),
            physical_rect=(100, 100, 400, 400),
            orientation="white",
        )
    )
    overlay.set_suggestions([MoveSuggestion(1, "e2e4", "e4", 30, None, ["e2e4"], 12)])
    overlay.show()

    # Wayland may ignore a board-sized window position, so the overlay must
    # cover the screen and paint the board at its global position.
    assert overlay.geometry() == screen.geometry()
    image = QImage(screen.geometry().size(), QImage.Format.Format_ARGB32)
    image.fill(0)
    overlay.render(image)

    # e2 center is (225, 325) inside the board, plus the board origin (100, 100).
    assert image.pixelColor(325, 425).alpha() > 0
    assert image.pixelColor(10, 10).alpha() == 0


def test_calibration_window_covers_the_screen(qtbot):
    screen = QGuiApplication.primaryScreen()
    window = CalibrationWindow(screen, [])
    qtbot.addWidget(window)

    window.start()

    # Wayland uses a normal frameless window (mutter paints black behind
    # fullscreen toplevels); other platforms use fullscreen. Either way the
    # window must cover the target screen.
    assert window.isVisible()
    assert window.geometry() == screen.geometry()


def test_calibration_requires_a_selection(qtbot):
    window = CalibrationWindow(QGuiApplication.primaryScreen(), [])
    qtbot.addWidget(window)

    window._accept()

    assert "Drag" in window._error_message


def test_calibration_accepts_a_selection(qtbot):
    screen = QGuiApplication.primaryScreen()
    window = CalibrationWindow(screen, [])
    qtbot.addWidget(window)
    window._selection = QRectF(10, 20, 100, 100)

    with qtbot.waitSignal(window.accepted) as blocker:
        window._accept()

    calibration = blocker.args[0]
    assert calibration.logical_x == 10 + screen.geometry().x()
    assert calibration.logical_y == 20 + screen.geometry().y()
    assert calibration.logical_size == 100
    assert calibration.physical_size == round(100 * screen.devicePixelRatio())
