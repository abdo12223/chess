from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QGuiApplication, QImage

from src.core.types import MoveSuggestion
from src.ui.calibrator import CalibrationWindow
from src.ui.control_panel import ControlPanel
from src.ui.overlay import OverlayWindow
from src.utils.platform.overlay import NoopOverlayBackend
from src.vision.geometry import BoardGeometry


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


def test_calibration_window_covers_the_screen(qtbot):
    screen = QGuiApplication.primaryScreen()
    window = CalibrationWindow(screen, [])
    qtbot.addWidget(window)

    window.start()

    assert window.isFullScreen()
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
