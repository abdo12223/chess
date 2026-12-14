"""Application controller: wires the Qt UI to the analysis worker."""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

import chess
from PySide6.QtCore import QObject, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import QApplication, QMessageBox

from src.config.store import AppSettings, BoardCalibration, ConfigStore
from src.config.settings import ASSETS_DIR, PROJECT_ROOT
from src.chess_logic.stockfish_engine import StockfishEngine, find_engine_path
from src.chess_logic.turn_detection import TurnTracker
from src.core.types import AnalysisContext, AnalysisResult, BoardObservation
from src.core.worker import AnalysisWorker, MockEngine
from src.ml.predictor import MockPiecePredictor, TorchPiecePredictor
from src.ui.calibrator import CalibrationWindow
from src.ui.control_panel import ControlPanel
from src.ui.overlay import OverlayWindow
from src.utils.platform import Platform, create_platform
from src.utils.platform.capture import MockCapture
from src.vision.geometry import BoardGeometry

logger = logging.getLogger(__name__)


def resolve_model_checkpoint(
    settings: AppSettings,
    *,
    project_root: Path | None = None,
    assets_dir: Path | None = None,
) -> Path | None:
    """Resolve an explicit model path or the supported default checkpoints.

    Relative explicit paths are rooted at the project directory. An explicitly
    configured missing path is returned as-is so worker startup reports the
    configuration error instead of silently selecting a mock model.
    """
    project_root = Path(project_root or PROJECT_ROOT)
    assets_dir = Path(assets_dir or ASSETS_DIR)
    configured = settings.model_path.strip()
    if configured:
        path = Path(configured).expanduser()
        return path if path.is_absolute() else project_root / path

    candidates = (
        assets_dir / "models" / "best_cnn.pt",
        project_root / "models" / "best_cnn.pt",
    )
    return next((path for path in candidates if path.is_file()), None)


def make_predictor_factory(
    settings: AppSettings,
    *,
    force_mock: bool,
    project_root: Path | None = None,
    assets_dir: Path | None = None,
) -> Callable[[], object]:
    """Choose the configured checkpoint; mock only when forced or absent."""
    if force_mock or settings.use_mock_capture:
        return MockPiecePredictor
    path = resolve_model_checkpoint(
        settings,
        project_root=project_root,
        assets_dir=assets_dir,
    )
    if path is None:
        return MockPiecePredictor
    return lambda: TorchPiecePredictor.from_checkpoint(path)


class AppController(QObject):
    stop_requested = Signal()
    force_requested = Signal()

    def __init__(
        self,
        store: ConfigStore,
        *,
        force_mock: bool = False,
        qt_platform: str | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._store = store
        self._settings: AppSettings = store.load_settings()
        self._calibration: BoardCalibration | None = store.load_calibration()
        self._geometry: BoardGeometry | None = None
        self._platform: Platform = create_platform(
            force_mock=force_mock, qt_platform=qt_platform
        )
        self._force_mock = force_mock
        self._thread: QThread | None = None
        self._worker: AnalysisWorker | None = None
        self._calibrator: CalibrationWindow | None = None
        self._preview_generation = 0
        self._shutting_down = False

        self._panel = ControlPanel()
        self._overlay = OverlayWindow(self._platform.overlay_backend)
        self._connect_panel()

    # ------------------------------------------------------------------ setup
    def _connect_panel(self) -> None:
        panel = self._panel
        panel.calibrate_requested.connect(self.calibrate)
        panel.start_requested.connect(self.start_watching)
        panel.stop_requested.connect(self.stop_watching)
        panel.analyse_now_requested.connect(self.analyse_now)
        panel.side_changed.connect(self.set_side)
        panel.orientation_changed.connect(self.set_orientation)
        panel.opacity_changed.connect(self.set_opacity)
        panel.show_all_changed.connect(self.set_show_all)
        panel.always_on_top_changed.connect(self.set_always_on_top)
        panel.mock_changed.connect(self.set_mock_mode)
        panel.closing.connect(self.shutdown)

    def start(self) -> None:
        panel = self._panel
        panel.set_side(self._settings.side_to_move)
        panel.set_orientation(self._settings.orientation)
        panel.set_opacity(self._settings.overlay_opacity)
        panel.set_show_all(self._settings.show_all_moves)
        panel.set_always_on_top(self._settings.always_on_top)
        panel.set_mock_mode(self._effective_mock())
        panel.set_model_label(self._model_label())
        panel.set_engine_label(self._engine_label())
        panel.set_mock_available(
            self._platform.supports_capture and not self._platform.is_mock,
            self._platform.warning
            or "Demo mode uses a synthetic board and mock model.",
        )

        if self._calibration is not None:
            self._apply_calibration(self._calibration, preview=False)
            panel.set_state("idle", "Board calibrated. Press Start.")
        else:
            panel.set_calibrated(False)
            panel.set_state("idle", "Calibrate the board to begin.")

        if self._platform.warning:
            panel.set_state("idle", self._platform.warning)

        panel.show()
        self._position_panel()

    # --------------------------------------------------------------- calibration
    def calibrate(self) -> None:
        self.stop_watching()
        self._overlay.hide()

        screen = (
            QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        )
        if screen is None:
            self._panel.set_state("error", "No screen available for calibration.")
            return

        monitors = self._get_monitors()
        self._calibrator = CalibrationWindow(
            screen,
            monitors,
            orientation=self._settings.orientation,
        )
        self._calibrator.accepted.connect(self._on_calibration_accepted)
        self._calibrator.cancelled.connect(self._on_calibration_cancelled)
        self._panel.set_state(
            "calibrating",
            "Drag around the chess board. Enter to confirm, Esc to cancel.",
        )
        self._calibrator.start()

    def _on_calibration_accepted(self, calibration: BoardCalibration) -> None:
        self._calibrator = None
        self._calibration = calibration
        self._settings.orientation = calibration.orientation
        self._store.save_calibration(calibration)
        self._store.save_settings(self._settings)
        self._apply_calibration(calibration, preview=True)
        self._panel.set_orientation(calibration.orientation)
        self._panel.set_state("idle", "Board calibrated. Press Start.")
        self._position_panel()

    def _on_calibration_cancelled(self) -> None:
        self._calibrator = None
        if self._calibration is not None:
            self._panel.set_state(
                "idle", "Calibration cancelled. Existing calibration kept."
            )
        else:
            self._panel.set_state("idle", "Calibration cancelled.")

    def _apply_calibration(
        self, calibration: BoardCalibration, *, preview: bool
    ) -> None:
        self._geometry = BoardGeometry.from_calibration(calibration)
        self._overlay.set_board_geometry(self._geometry)
        self._overlay.set_opacity(self._settings.overlay_opacity)
        self._overlay.set_show_all(self._settings.show_all_moves)
        self._panel.set_calibrated(True)
        if preview:
            self._preview_generation += 1
            generation = self._preview_generation
            self._overlay.set_test_mode(True)
            self._overlay.show()
            QTimer.singleShot(2200, lambda: self._end_preview(generation))
        else:
            self._overlay.set_test_mode(False)
            self._overlay.hide()

    def _end_preview(self, generation: int) -> None:
        if generation != self._preview_generation:
            return
        self._overlay.set_test_mode(False)
        self._overlay.clear()
        if self._thread is None:
            self._overlay.hide()

    def _get_monitors(self) -> list[dict]:
        try:
            capture = self._platform.capture_factory()
            try:
                return capture.monitors()
            finally:
                capture.close()
        except Exception:
            logger.exception("Could not read monitor list")
            return []

    # ------------------------------------------------------------------ worker
    def start_watching(self) -> None:
        if self._thread is not None:
            return
        if self._geometry is None:
            QMessageBox.information(
                self._panel,
                "Calibrate first",
                "Select the board area before starting the analysis.",
            )
            return

        use_mock = self._effective_mock()
        capture_factory = MockCapture if use_mock else self._platform.capture_factory
        engine_factory, engine_label = self._make_engine_factory()

        my_color = self._settings.side_to_move
        context = AnalysisContext(
            turn=chess.WHITE if my_color == "white" else chess.BLACK,
            orientation=self._settings.orientation,
            castling=None,
            en_passant=None,
            multipv=self._settings.multipv,
            time_limit=self._settings.engine_time_limit,
            depth=self._settings.engine_depth,
        )
        turn_tracker = TurnTracker(my_color, initial_turn=context.turn)
        hide_overlay = (
            self._platform.overlay_backend.needs_hide_during_capture and not use_mock
        )

        worker = AnalysisWorker(
            capture_factory,
            make_predictor_factory(
                self._settings, force_mock=self._effective_mock()
            ),
            engine_factory,
            self._settings,
            self._geometry,
            context,
            hide_overlay_during_capture=hide_overlay,
            turn_tracker=turn_tracker,
        )
        thread = QThread(self)
        worker.moveToThread(thread)
        thread.started.connect(worker.start)
        worker.status_changed.connect(self._on_status)
        worker.observation_ready.connect(self._on_observation)
        worker.analysis_ready.connect(self._on_analysis)
        worker.error_occurred.connect(self._on_worker_error)
        worker.capture_starting.connect(self._overlay.hide_for_capture)
        worker.capture_finished.connect(self._overlay.show_after_capture)
        # Direct: QThread.quit() is thread-safe and must run even while the
        # main thread is blocked in stop_watching()'s wait().
        worker.finished.connect(thread.quit, Qt.ConnectionType.DirectConnection)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(lambda: self._on_thread_finished(thread))
        self.stop_requested.connect(worker.stop)
        self.force_requested.connect(worker.force)

        self._thread = thread
        self._worker = worker
        self._panel.set_started(True)
        self._panel.set_model_label(self._model_label())
        self._panel.set_engine_label(engine_label)
        self._panel.set_state("watching", "Starting analysis...")
        self._overlay.set_capture_restore_allowed(True)
        self._overlay.set_test_mode(False)
        self._overlay.clear()
        self._overlay.show()
        thread.start()

    def stop_watching(self) -> None:
        thread = self._thread
        self._overlay.set_capture_restore_allowed(False)
        if thread is None:
            self._panel.set_started(False)
            self._overlay.clear()
            self._overlay.hide()
            return

        self._panel.set_started(False)
        self.stop_requested.emit()
        if not thread.wait(5000):
            logger.warning(
                "Analysis thread did not stop within 5 seconds; asking it to quit"
            )
            thread.quit()
            if not thread.wait(2000):
                logger.error(
                    "Analysis thread is still running; it will be terminated on shutdown"
                )
                self._overlay.clear()
                self._overlay.hide()
                self._panel.set_state("error", "Analysis did not stop cleanly.")
                return
        self._on_thread_finished(thread)
        self._overlay.clear()
        self._overlay.hide()
        self._panel.set_state("idle", "Stopped.")

    def _on_thread_finished(self, thread: QThread) -> None:
        if self._thread is not thread:
            return
        self._thread = None
        self._worker = None
        self._panel.set_started(False)
        self._overlay.clear()
        self._overlay.set_capture_restore_allowed(False)
        self._overlay.hide()

    def analyse_now(self) -> None:
        if self._geometry is None:
            QMessageBox.information(
                self._panel,
                "Calibrate first",
                "Select the board area before analysing.",
            )
            return
        if self._thread is None:
            self.start_watching()
            QTimer.singleShot(200, self.force_requested.emit)
        else:
            self.force_requested.emit()

    def _make_engine_factory(self):
        if self._force_mock:
            return MockEngine, "Engine: mock (demo mode)"
        path = find_engine_path(self._settings.engine_path)
        if path is not None:
            return (
                lambda: StockfishEngine(
                    path,
                    multipv=self._settings.multipv,
                    time_limit=self._settings.engine_time_limit,
                ),
                f"Engine: Stockfish ({path.name})",
            )
        return MockEngine, "Engine: mock (Stockfish not found)"

    def _model_label(self) -> str:
        if self._effective_mock():
            return "Model: mock (demo mode)"
        path = resolve_model_checkpoint(self._settings)
        if path is None:
            return "Model: mock (no checkpoint)"
        if not path.is_file():
            return f"Model: checkpoint missing ({path})"
        return f"Model: ResNet-18 ({path.name})"

    def _engine_label(self) -> str:
        if self._force_mock:
            return "Engine: mock (demo mode)"
        path = find_engine_path(self._settings.engine_path)
        if path is not None:
            return f"Engine: Stockfish ({path.name})"
        return "Engine: mock (Stockfish not found)"

    def _effective_mock(self) -> bool:
        return bool(
            self._force_mock
            or self._settings.use_mock_capture
            or not self._platform.supports_capture
            or self._platform.is_mock
        )

    # --------------------------------------------------------------- callbacks
    def _on_status(self, state: str, message: str) -> None:
        self._panel.set_state(state, message)

    def _on_observation(self, observation: BoardObservation) -> None:
        self._panel.set_fen(observation.fen)
        self._panel.set_confidence(observation.confidence)
        if not observation.valid:
            self._panel.set_suggestions([])
            self._overlay.clear()

    def _on_analysis(self, result: AnalysisResult) -> None:
        self._panel.set_analysis(result)
        if not result.is_my_turn and not result.forced:
            self._overlay.clear()
            self._panel.set_state("watching", "Waiting for opponent")
            return
        self._overlay.set_suggestions(result.suggestions)
        if result.suggestions:
            self._overlay.show()
        else:
            self._overlay.clear()

    def _on_worker_error(self, message: str) -> None:
        self._panel.set_state("error", message)
        self._overlay.clear()
        self._overlay.hide()

    # ----------------------------------------------------------------- settings
    def set_side(self, side: str) -> None:
        if side not in ("white", "black") or side == self._settings.side_to_move:
            return
        was_watching = self._thread is not None
        if was_watching:
            self.stop_watching()
        self._settings.side_to_move = side
        self._store.save_settings(self._settings)
        if was_watching:
            self.start_watching()

    def set_orientation(self, orientation: str) -> None:
        if (
            orientation not in ("white", "black")
            or orientation == self._settings.orientation
        ):
            return
        was_watching = self._thread is not None
        if was_watching:
            self.stop_watching()
        self._settings.orientation = orientation
        self._store.save_settings(self._settings)
        if self._calibration is not None:
            self._calibration.orientation = orientation
            self._store.save_calibration(self._calibration)
            self._geometry = BoardGeometry.from_calibration(self._calibration)
            self._overlay.set_board_geometry(self._geometry)
        if was_watching:
            self.start_watching()

    def set_opacity(self, value: int) -> None:
        self._settings.overlay_opacity = int(value)
        self._overlay.set_opacity(int(value))
        self._store.save_settings(self._settings)

    def set_show_all(self, enabled: bool) -> None:
        self._settings.show_all_moves = bool(enabled)
        self._overlay.set_show_all(bool(enabled))
        self._store.save_settings(self._settings)

    def set_always_on_top(self, enabled: bool) -> None:
        self._settings.always_on_top = bool(enabled)
        self._panel.set_always_on_top(bool(enabled))
        self._store.save_settings(self._settings)

    def set_mock_mode(self, enabled: bool) -> None:
        if not enabled and not self._platform.supports_capture:
            self._panel.set_mock_mode(True)
            self._panel.set_state(
                "error",
                "Real capture is not available on Wayland. Use an X11 session.",
            )
            return
        was_watching = self._thread is not None
        if was_watching:
            self.stop_watching()
        self._settings.use_mock_capture = bool(enabled)
        self._store.save_settings(self._settings)
        self._panel.set_engine_label(self._engine_label())
        if was_watching:
            self.start_watching()

    # ----------------------------------------------------------------- shutdown
    def _position_panel(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        available = screen.availableGeometry()
        width = self._panel.width()
        height = self._panel.height()
        x = available.right() - width - 24
        y = available.top() + 48

        if self._geometry is not None:
            board = self._geometry.logical_rect
            if (
                x < board.right()
                and x + width > board.left()
                and y < board.bottom()
                and y + height > board.top()
            ):
                x = available.left() + 24

        self._panel.move(max(available.left(), x), max(available.top(), y))

    def shutdown(self) -> None:
        if self._shutting_down:
            return
        self._shutting_down = True
        self.stop_watching()
        if self._thread is not None:
            # Last resort: never destroy a running QThread while the process exits.
            logger.error("Terminating the analysis thread during shutdown")
            self._thread.terminate()
            self._thread.wait(1000)
            self._thread = None
            self._worker = None
        self._store.save_settings(self._settings)
        try:
            self._platform.overlay_backend.restore_capture(self._overlay)
        except Exception:
            logger.debug("Could not restore overlay capture settings", exc_info=True)
        self._overlay.close()
        self._panel.close()
        app = QApplication.instance()
        if app is not None:
            app.quit()
