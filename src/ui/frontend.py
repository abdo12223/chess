"""Frontend coordinator: manages the three Qt windows of the app.

Pure UI code — no Stockfish, PyTorch, worker threads, or file saving here.
It owns:
  1. panel      (ControlPanel)      -> buttons, FEN, top moves, settings
  2. overlay    (OverlayWindow)     -> transparent arrows drawn on the board
  3. calibrator (CalibrationWindow) -> fullscreen drag box to pick the board
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import QApplication, QMessageBox

from src.config.store import AppSettings
from src.core.types import AnalysisResult, BoardObservation
from src.ui.calibrator import CalibrationWindow
from src.ui.control_panel import ControlPanel
from src.ui.overlay import OverlayWindow
from src.utils.platform.base import OverlayBackend
from src.vision.geometry import BoardGeometry

logger = logging.getLogger(__name__)


class ChessAssistantFrontend(QObject):
    """Owns the UI windows and updates them when the backend sends new data."""

    calibration_accepted = Signal(object)  # BoardCalibration
    calibration_cancelled = Signal()

    def __init__(
        self,
        overlay_backend: OverlayBackend,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._overlay_backend = overlay_backend
        self._geometry: BoardGeometry | None = None
        self._watching = False
        self._preview_id = 0
        self._calibrator: CalibrationWindow | None = None

        self.panel = ControlPanel()
        self.overlay = OverlayWindow(overlay_backend)

    # ------------------------------------------------------------ 1. windows
    def show(self) -> None:
        self.panel.show()
        self._place_panel_away_from_board()

    def close_and_quit(self) -> None:
        self.overlay.set_capture_restore_allowed(False)
        try:
            self._overlay_backend.restore_capture(self.overlay)
        except Exception:
            logger.debug("Could not restore overlay capture settings", exc_info=True)
        self.overlay.close()
        self.panel.close()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def open_calibration(
        self,
        monitors: list[dict],
        *,
        orientation: str,
        calibration_builder: Callable[..., object] | None = None,
    ) -> None:
        self.overlay.hide()
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        if screen is None:
            self.panel.set_state("error", "No screen available for calibration.")
            return

        self._calibrator = CalibrationWindow(
            screen,
            monitors,
            orientation=orientation,
            calibration_builder=calibration_builder,
        )
        self._calibrator.accepted.connect(self._on_calibration_accepted)
        self._calibrator.cancelled.connect(self._on_calibration_cancelled)
        self._calibrator.start()

    def _on_calibration_accepted(self, calibration: object) -> None:
        self._calibrator = None
        self.calibration_accepted.emit(calibration)

    def _on_calibration_cancelled(self) -> None:
        self._calibrator = None
        self.calibration_cancelled.emit()

    # ------------------------------------------------------ 2. state updates
    def apply_settings(self, settings: AppSettings, *, effective_mock: bool) -> None:
        self.panel.set_side(settings.side_to_move)
        self.panel.set_orientation(settings.orientation)
        self.panel.set_opacity(settings.overlay_opacity)
        self.panel.set_show_all(settings.show_all_moves)
        self.panel.set_always_on_top(settings.always_on_top)
        self.panel.set_mock_mode(effective_mock)

        self.overlay.set_opacity(settings.overlay_opacity)
        self.overlay.set_show_all(settings.show_all_moves)

    def apply_calibration(self, geometry: BoardGeometry | None, preview: bool) -> None:
        self._geometry = geometry
        if geometry is None:
            self.panel.set_calibrated(False)
            self.overlay.clear()
            self.overlay.hide()
            return

        self.overlay.set_board_geometry(geometry)
        self.panel.set_calibrated(True)
        if preview:
            self._show_calibration_preview()
            self._place_panel_away_from_board()
        else:
            self.overlay.set_test_mode(False)
            if not self._watching:
                self.overlay.hide()

    def _show_calibration_preview(self) -> None:
        self._preview_id += 1
        current_id = self._preview_id
        self.overlay.set_test_mode(True)
        self.overlay.show()
        QTimer.singleShot(2200, lambda: self._hide_preview(current_id))

    def _hide_preview(self, preview_id: int) -> None:
        if preview_id != self._preview_id:
            return
        self.overlay.set_test_mode(False)
        self.overlay.clear()
        if not self._watching:
            self.overlay.hide()

    def set_watching(self, watching: bool) -> None:
        self._watching = bool(watching)
        self.panel.set_started(self._watching)
        self.overlay.set_capture_restore_allowed(self._watching)
        self.overlay.set_test_mode(False)
        self.overlay.clear()
        if self._watching:
            self.overlay.show()
        else:
            self.overlay.hide()

    # ----------------------------------------------------- 3. display updates
    def set_state(self, state: str, message: str) -> None:
        self.panel.set_state(state, message)

    def set_info(self, model_label: str, engine_label: str) -> None:
        self.panel.set_model_label(model_label)
        self.panel.set_engine_label(engine_label)

    def set_mock_available(self, available: bool, reason: str) -> None:
        self.panel.set_mock_available(available, reason)

    def show_observation(self, observation: BoardObservation) -> None:
        self.panel.set_fen(observation.fen)
        self.panel.set_confidence(observation.confidence)
        if not observation.valid:
            self.panel.set_suggestions([])
            self.overlay.clear()

    def show_analysis(self, result: AnalysisResult) -> None:
        self.panel.set_analysis(result)
        if not result.is_my_turn and not result.forced:
            self.overlay.clear()
            self.panel.set_state("watching", "Waiting for opponent")
            return
        self.overlay.set_suggestions(result.suggestions)
        if result.suggestions:
            self.overlay.show()
        else:
            self.overlay.clear()

    def show_error(self, message: str) -> None:
        self.panel.set_state("error", message)
        self.overlay.clear()
        self.overlay.hide()

    def show_notice(self, title: str, message: str) -> None:
        QMessageBox.information(self.panel, title, message)

    # ----------------------------------------------------------- 4. placement
    def _place_panel_away_from_board(self) -> None:
        """Put the control panel on the right edge (or left if it covers the board)."""
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        w, h = self.panel.width(), self.panel.height()
        x = area.right() - w - 24
        y = area.top() + 48

        if self._geometry is not None:
            board = self._geometry.logical_rect
            overlaps = (
                x < board.right()
                and x + w > board.left()
                and y < board.bottom()
                and y + h > board.top()
            )
            if overlaps:
                x = area.left() + 24

        self.panel.move(max(area.left(), x), max(area.top(), y))
