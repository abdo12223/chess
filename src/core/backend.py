"""Backend service: settings, calibration, ML model, Stockfish, and worker thread.

Pure backend code — no Qt widgets or windows here.
It receives commands from the UI (start, stop, change setting) and emits
signals whenever the state, board, or suggested moves change.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

import chess
from PySide6.QtCore import QObject, QRectF, Qt, QThread, QTimer, Signal

from src.chess_logic.stockfish_engine import StockfishEngine, find_engine_path
from src.chess_logic.turn_detection import TurnTracker
from src.config.settings import ASSETS_DIR, PROJECT_ROOT
from src.config.store import AppSettings, BoardCalibration, ConfigStore
from src.core.types import AnalysisContext
from src.core.worker import AnalysisWorker, MockEngine
from src.ml.predictor import MockPiecePredictor, TorchPiecePredictor
from src.utils.platform import Platform, create_platform
from src.utils.platform.capture import MockCapture
from src.vision.geometry import (
    BoardGeometry,
    find_monitor_for_screen,
    make_calibration,
)

logger = logging.getLogger(__name__)


# ----------------------------------------------------------------- model helper
def resolve_model_checkpoint(
    settings: AppSettings,
    *,
    project_root: Path | None = None,
    assets_dir: Path | None = None,
) -> Path | None:
    """Find the trained ResNet-18 checkpoint path (or None if not present)."""
    root = Path(project_root or PROJECT_ROOT)
    assets = Path(assets_dir or ASSETS_DIR)

    configured = settings.model_path.strip()
    if configured:
        path = Path(configured).expanduser()
        return path if path.is_absolute() else root / path

    for candidate in (assets / "models" / "best_cnn.pt", root / "models" / "best_cnn.pt"):
        if candidate.is_file():
            return candidate
    return None


def make_predictor_factory(
    settings: AppSettings,
    *,
    force_mock: bool,
    project_root: Path | None = None,
    assets_dir: Path | None = None,
) -> Callable[[], object]:
    """Return a function that creates either the real ResNet-18 or mock model."""
    if force_mock or settings.use_mock_capture:
        return MockPiecePredictor

    path = resolve_model_checkpoint(
        settings, project_root=project_root, assets_dir=assets_dir
    )
    if path is None:
        return MockPiecePredictor
    return lambda: TorchPiecePredictor.from_checkpoint(path)


# ---------------------------------------------------------------------- backend
class ChessAssistantBackend(QObject):
    """Runs all non-UI logic and notifies the frontend through Qt signals."""

    # Internal signals sent to the background worker thread
    _stop_worker = Signal()
    _force_worker = Signal()

    # Signals sent to the frontend (UI listens to these)
    state_changed = Signal(str, str)             # (state, message)
    observation_ready = Signal(object)           # BoardObservation
    analysis_ready = Signal(object)              # AnalysisResult
    calibration_changed = Signal(object, bool)   # (BoardGeometry | None, preview)
    watching_changed = Signal(bool)              # True while running
    settings_changed = Signal(object)            # AppSettings
    info_changed = Signal(str, str)              # (model_label, engine_label)
    mock_availability_changed = Signal(bool, str)
    capture_starting = Signal()
    capture_finished = Signal()
    notice_requested = Signal(str, str)          # (title, message)
    error_occurred = Signal(str)
    shutdown_done = Signal()

    def __init__(
        self,
        store: ConfigStore,
        *,
        force_mock: bool = False,
        qt_platform: str | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.settings: AppSettings = store.load_settings()
        self.calibration: BoardCalibration | None = store.load_calibration()
        self.geometry: BoardGeometry | None = None
        self.platform: Platform = create_platform(
            force_mock=force_mock, qt_platform=qt_platform
        )

        self._force_mock = force_mock
        self._thread: QThread | None = None
        self._worker: AnalysisWorker | None = None
        self._shutting_down = False

    # ------------------------------------------------------------ 1. startup
    def initialize(self) -> None:
        """Send saved settings and calibration to the frontend at startup."""
        self.settings_changed.emit(self.settings)
        self.info_changed.emit(self.model_label(), self.engine_label())
        self.mock_availability_changed.emit(
            self.platform.supports_capture and not self.platform.is_mock,
            self.platform.warning
            or "Demo mode uses a synthetic board and mock classifier.",
        )

        if self.calibration is not None:
            self.geometry = BoardGeometry.from_calibration(self.calibration)
            self.calibration_changed.emit(self.geometry, False)
            self.state_changed.emit("idle", "Board calibrated. Press Start.")
        else:
            self.calibration_changed.emit(None, False)
            self.state_changed.emit("idle", "Calibrate the board to begin.")

        if self.platform.warning:
            self.state_changed.emit("idle", self.platform.warning)

    # --------------------------------------------------------- 2. calibration
    def prepare_calibration(self) -> list[dict]:
        """Stop monitoring and return connected monitors for calibration."""
        self.stop_watching()
        self.state_changed.emit(
            "calibrating",
            "Drag around the chess board. Enter to confirm, Esc to cancel.",
        )
        try:
            capture = self.platform.capture_factory()
            try:
                return capture.monitors()
            finally:
                capture.close()
        except Exception:
            logger.exception("Could not read monitor list")
            return []

    def build_calibration(
        self,
        *,
        screen_name: str,
        screen_size: tuple[float, float],
        window_origin: tuple[float, float],
        selection: QRectF,
        dpr: float,
        monitors: list[dict],
        orientation: str,
    ) -> BoardCalibration:
        """Convert the rectangle drawn by the user into saved coordinates."""
        monitor = find_monitor_for_screen(
            screen_name, screen_size[0], screen_size[1], dpr, monitors
        )
        return make_calibration(
            window_origin, selection, dpr, monitor, screen_name, orientation
        )

    def accept_calibration(self, calibration: BoardCalibration) -> None:
        self.calibration = calibration
        self.settings.orientation = calibration.orientation
        self.store.save_calibration(calibration)
        self.store.save_settings(self.settings)

        self.geometry = BoardGeometry.from_calibration(calibration)
        self.settings_changed.emit(self.settings)
        self.calibration_changed.emit(self.geometry, True)
        self.state_changed.emit("idle", "Board calibrated. Press Start.")

    def cancel_calibration(self) -> None:
        msg = (
            "Calibration cancelled. Existing calibration kept."
            if self.calibration is not None
            else "Calibration cancelled."
        )
        self.state_changed.emit("idle", msg)

    # ---------------------------------------------------- 3. start / stop loop
    def start_watching(self) -> None:
        if self._thread is not None:
            return
        if self.geometry is None:
            self.notice_requested.emit(
                "Calibrate first",
                "Select the board area before starting the analysis.",
            )
            return

        use_mock = self.effective_mock()
        capture_factory = MockCapture if use_mock else self.platform.capture_factory
        predictor_factory = make_predictor_factory(self.settings, force_mock=use_mock)
        engine_factory, engine_label = self._make_engine_factory()

        turn = chess.WHITE if self.settings.side_to_move == "white" else chess.BLACK
        context = AnalysisContext(
            turn=turn,
            orientation=self.settings.orientation,
            multipv=self.settings.multipv,
            time_limit=self.settings.engine_time_limit,
            depth=self.settings.engine_depth,
        )
        turn_tracker = (
            TurnTracker(self.settings.side_to_move, initial_turn=turn)
            if self.settings.auto_turn
            else None
        )
        hide_overlay = (
            self.platform.overlay_backend.needs_hide_during_capture and not use_mock
        )

        # Create the worker and move it to a background thread
        worker = AnalysisWorker(
            capture_factory,
            predictor_factory,
            engine_factory,
            self.settings,
            self.geometry,
            context,
            hide_overlay_during_capture=hide_overlay,
            turn_tracker=turn_tracker,
        )
        thread = QThread(self)
        worker.moveToThread(thread)

        # Connect worker lifecycle and outputs
        thread.started.connect(worker.start)
        worker.status_changed.connect(self.state_changed)
        worker.observation_ready.connect(self.observation_ready)
        worker.analysis_ready.connect(self.analysis_ready)
        worker.error_occurred.connect(self._on_worker_error)
        worker.capture_starting.connect(self.capture_starting)
        worker.capture_finished.connect(self.capture_finished)
        worker.finished.connect(thread.quit, Qt.ConnectionType.DirectConnection)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(lambda: self._clear_thread(thread))
        self._stop_worker.connect(worker.stop)
        self._force_worker.connect(worker.force)

        self._thread = thread
        self._worker = worker
        self.watching_changed.emit(True)
        self.info_changed.emit(self.model_label(), engine_label)
        self.state_changed.emit("watching", "Starting analysis...")
        thread.start()

    def stop_watching(self) -> None:
        thread = self._thread
        self.watching_changed.emit(False)
        if thread is None:
            return

        self._stop_worker.emit()
        if not thread.wait(5000):
            logger.warning("Worker did not stop in 5s; requesting thread quit")
            thread.quit()
            if not thread.wait(2000):
                logger.error("Worker thread is still running")
                self.state_changed.emit("error", "Analysis did not stop cleanly.")
                return

        self._clear_thread(thread)
        self.state_changed.emit("idle", "Stopped.")

    def analyse_now(self) -> None:
        if self.geometry is None:
            self.notice_requested.emit(
                "Calibrate first", "Select the board area before analysing."
            )
            return
        if self._thread is None:
            self.start_watching()
            QTimer.singleShot(200, self._force_worker.emit)
        else:
            self._force_worker.emit()

    def _clear_thread(self, thread: QThread) -> None:
        if self._thread is thread:
            self._thread = None
            self._worker = None
            self.watching_changed.emit(False)

    def _on_worker_error(self, message: str) -> None:
        self.error_occurred.emit(message)
        self.state_changed.emit("error", message)

    # ------------------------------------------------------------ 4. settings
    def _save_and_restart_if_needed(self, change_fn: Callable[[], None]) -> None:
        """Apply a setting that requires restarting the worker if running."""
        was_running = self._thread is not None
        if was_running:
            self.stop_watching()
        change_fn()
        self.store.save_settings(self.settings)
        self.settings_changed.emit(self.settings)
        if was_running:
            self.start_watching()

    def set_side(self, side: str) -> None:
        if side not in ("white", "black") or side == self.settings.side_to_move:
            return
        self._save_and_restart_if_needed(
            lambda: setattr(self.settings, "side_to_move", side)
        )

    def set_orientation(self, orientation: str) -> None:
        if orientation not in ("white", "black") or orientation == self.settings.orientation:
            return

        def apply() -> None:
            self.settings.orientation = orientation
            if self.calibration is not None:
                self.calibration.orientation = orientation
                self.store.save_calibration(self.calibration)
                self.geometry = BoardGeometry.from_calibration(self.calibration)
                self.calibration_changed.emit(self.geometry, False)

        self._save_and_restart_if_needed(apply)

    def set_opacity(self, value: int) -> None:
        self.settings.overlay_opacity = max(20, min(255, int(value)))
        self.store.save_settings(self.settings)
        self.settings_changed.emit(self.settings)

    def set_show_all(self, enabled: bool) -> None:
        self.settings.show_all_moves = bool(enabled)
        self.store.save_settings(self.settings)
        self.settings_changed.emit(self.settings)

    def set_always_on_top(self, enabled: bool) -> None:
        self.settings.always_on_top = bool(enabled)
        self.store.save_settings(self.settings)
        self.settings_changed.emit(self.settings)

    def set_mock_mode(self, enabled: bool) -> None:
        if not enabled and not self.platform.supports_capture:
            self.settings_changed.emit(self.settings)
            self.state_changed.emit(
                "error",
                self.platform.warning or "Real capture is unavailable on this session.",
            )
            return

        def apply() -> None:
            self.settings.use_mock_capture = bool(enabled)
            self.info_changed.emit(self.model_label(), self.engine_label())

        self._save_and_restart_if_needed(apply)

    # ------------------------------------------------------ 5. status & labels
    def effective_mock(self) -> bool:
        return bool(
            self._force_mock
            or self.settings.use_mock_capture
            or not self.platform.supports_capture
            or self.platform.is_mock
        )

    def model_label(self) -> str:
        if self.effective_mock():
            return "Model: mock (demo mode)"
        path = resolve_model_checkpoint(self.settings)
        if path is None:
            return "Model: mock (no checkpoint)"
        if not path.is_file():
            return f"Model: checkpoint missing ({path})"
        return f"Model: ResNet-18 ({path.name})"

    def engine_label(self) -> str:
        return self._make_engine_factory()[1]

    def _make_engine_factory(self):
        if self._force_mock:
            return MockEngine, "Engine: mock (demo mode)"
        path = find_engine_path(self.settings.engine_path)
        if path is None:
            return MockEngine, "Engine: mock (Stockfish not found)"
        factory = lambda: StockfishEngine(  # noqa: E731
            path,
            multipv=self.settings.multipv,
            time_limit=self.settings.engine_time_limit,
        )
        return factory, f"Engine: Stockfish ({path.name})"

    # ------------------------------------------------------------ 6. shutdown
    def shutdown(self) -> None:
        if self._shutting_down:
            return
        self._shutting_down = True
        self.stop_watching()
        if self._thread is not None:
            logger.error("Terminating stuck worker thread during shutdown")
            self._thread.terminate()
            self._thread.wait(1000)
            self._thread = None
            self._worker = None
        self.store.save_settings(self.settings)
        self.shutdown_done.emit()
