"""Qt worker that runs capture, inference and engine analysis off the UI thread.

The worker owns its QTimer, capture backend and engine. It is moved to a
QThread by the controller and communicates only through signals.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

from PySide6.QtCore import QObject, QTimer, Signal, Slot

from src.config.store import AppSettings
from src.chess_logic.board_state_builder import BoardStateBuilder
from src.chess_logic.turn_detection import TurnTracker
from src.core.pipeline import AnalysisPipeline
from src.core.types import (
    AnalysisContext,
    AnalysisResult,
    BoardObservation,
)
from src.utils.platform.base import CaptureBackend
from src.vision.board_splitter import BoardSplitter
from src.vision.change_detector import ChangeDetector
from src.vision.geometry import BoardGeometry

logger = logging.getLogger(__name__)


class MockEngine:
    """A deterministic engine used until a Stockfish binary is configured."""

    name = "Mock engine"

    _PREFERRED = (
        "e2e4",
        "d2d4",
        "g1f3",
        "c2c4",
        "e7e5",
        "d7d5",
        "g8f6",
        "c7c5",
        "b1c3",
        "b8c6",
        "f1c4",
        "f8c5",
    )

    def start(self) -> None:
        pass

    def analyse_top_moves(
        self,
        fen: str,
        *,
        multipv: int = 3,
        time_limit: float | None = None,
        depth: int | None = None,
    ) -> list:
        import chess

        from src.core.types import MoveSuggestion

        board = chess.Board(fen)
        if not board.is_valid():
            raise ValueError("Invalid chess position")

        legal = list(board.legal_moves)
        ordered = []
        for uci in self._PREFERRED:
            move = chess.Move.from_uci(uci)
            if move in legal and move not in ordered:
                ordered.append(move)
        for move in legal:
            if move not in ordered:
                ordered.append(move)
            if len(ordered) >= multipv:
                break

        suggestions = []
        for rank, move in enumerate(ordered[:multipv], start=1):
            suggestions.append(
                MoveSuggestion(
                    rank=rank,
                    uci=move.uci(),
                    san=board.san(move),
                    score_cp=35 - (rank - 1) * 20,
                    mate=None,
                    pv=[move.uci()],
                    depth=12,
                )
            )
        return suggestions

    def stop(self) -> None:
        pass


class AnalysisWorker(QObject):
    status_changed = Signal(str, str)
    observation_ready = Signal(object)
    analysis_ready = Signal(object)
    error_occurred = Signal(str)
    capture_starting = Signal()
    capture_finished = Signal()
    finished = Signal()

    def __init__(
        self,
        capture_factory: Callable[[], CaptureBackend],
        predictor_factory: Callable[[], object],
        engine_factory: Callable[[], object],
        settings: AppSettings,
        geometry: BoardGeometry,
        context: AnalysisContext,
        *,
        hide_overlay_during_capture: bool = False,
        turn_tracker: TurnTracker | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._capture_factory = capture_factory
        self._predictor_factory = predictor_factory
        self._engine_factory = engine_factory
        self._settings = settings
        self._geometry = geometry
        self._context = context
        self._hide_overlay_during_capture = hide_overlay_during_capture
        self._turn_tracker = turn_tracker

        self._timer: QTimer | None = None
        self._capture: CaptureBackend | None = None
        self._engine = None
        self._pipeline: AnalysisPipeline | None = None
        self._change = ChangeDetector()
        self._running = False
        self._pending_change = False
        self._first_frame = True
        self._cache: dict[str, list] = {}
        self._finished_emitted = False
        self._force_next = False
        self._generation = 0

    @Slot()
    def start(self) -> None:
        if self._running:
            return
        self._finished_emitted = False
        try:
            self._capture = self._capture_factory()
            self._engine = self._engine_factory()
            if hasattr(self._engine, "start"):
                self._engine.start()
            predictor = self._predictor_factory()
            self._pipeline = AnalysisPipeline(
                predictor,
                self._engine,
                builder=BoardStateBuilder(),
                splitter=BoardSplitter(),
            )
        except Exception as exc:
            logger.exception("Could not start analysis worker")
            self.error_occurred.emit(str(exc))
            self.status_changed.emit("error", str(exc))
            self._emit_finished()
            return

        self._running = True
        self._timer = QTimer()
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._tick)
        self.status_changed.emit("watching", "Watching the board")
        self._schedule(0)

    @Slot()
    def force(self) -> None:
        if not self._running:
            return
        self._change.reset()
        self._pending_change = False
        self._first_frame = True
        self._cache.clear()
        self._force_next = True
        self._generation += 1
        self._schedule(0)

    @Slot()
    def stop(self) -> None:
        if not self._running and self._finished_emitted:
            return
        self._running = False
        self._generation += 1
        if self._timer is not None:
            self._timer.stop()
            self._timer = None
        self._close_resources()
        self.status_changed.emit("idle", "Stopped")
        self._emit_finished()

    def _close_resources(self) -> None:
        if self._engine is not None:
            try:
                self._engine.stop()
            except Exception:
                logger.exception("Error while stopping engine")
            self._engine = None
        if self._capture is not None:
            try:
                self._capture.close()
            except Exception:
                logger.exception("Error while closing capture backend")
            self._capture = None
        self._pipeline = None

    def _emit_finished(self) -> None:
        if not self._finished_emitted:
            self._finished_emitted = True
            self.finished.emit()

    def _schedule(self, delay_ms: int) -> None:
        if self._running and self._timer is not None:
            self._timer.start(max(0, int(delay_ms)))

    def _capture_frame(self):
        if self._capture is None:
            raise RuntimeError("Capture backend is not running")
        if self._hide_overlay_during_capture:
            self.capture_starting.emit()
            # Give the UI thread a moment to hide the overlay before the grab.
            time.sleep(0.05)
        try:
            return self._capture.capture(self._geometry.physical_rect)
        finally:
            if self._hide_overlay_during_capture:
                self.capture_finished.emit()

    @Slot()
    def _tick(self) -> None:
        if not self._running:
            return

        interval = max(250, int(self._settings.capture_interval_ms))
        capture_started = time.perf_counter()
        try:
            frame = self._capture_frame()
            capture_ms = int((time.perf_counter() - capture_started) * 1000)
            changed = self._change.detect_change(frame)

            if changed:
                self._pending_change = True
                self._first_frame = False
                self.status_changed.emit("watching", "Board changed, confirming...")
                self._schedule(max(100, int(self._settings.confirmation_delay_ms)))
                return

            if self._pending_change or self._first_frame:
                self._pending_change = False
                self._first_frame = False
                self._analyse(frame, capture_ms)
                self._schedule(interval)
                return

            self._schedule(interval)
        except Exception as exc:
            logger.exception("Capture loop failed")
            self.error_occurred.emit(str(exc))
            self.status_changed.emit("error", str(exc))
            self._schedule(interval)

    def _analyse(self, frame, capture_ms: int) -> None:
        if self._pipeline is None:
            return
        force = self._force_next
        self._force_next = False
        generation = self._generation
        self.status_changed.emit("analysing", "Analysing position...")
        started = time.perf_counter()
        try:
            result = self._pipeline.analyze(
                frame,
                self._context,
                cache=self._cache,
                turn_tracker=self._turn_tracker,
                force=force,
            )
        except Exception as exc:
            logger.exception("Analysis failed")
            self.error_occurred.emit(str(exc))
            self.status_changed.emit("error", str(exc))
            return

        if generation != self._generation:
            logger.info("Discarding a stale analysis result")
            return

        observation: BoardObservation = result.observation
        self.observation_ready.emit(observation)

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        analysis = AnalysisResult(
            fen=observation.fen,
            suggestions=result.suggestions,
            depth=max(
                (suggestion.depth for suggestion in result.suggestions), default=0
            ),
            elapsed_ms=elapsed_ms,
            capture_ms=capture_ms,
            split_ms=result.split_ms,
            predict_ms=result.predict_ms,
            engine_ms=result.engine_ms,
            confidence=observation.confidence,
            engine_name=str(getattr(self._engine, "name", "")),
            is_my_turn=result.is_my_turn,
            forced=result.forced,
        )
        self.analysis_ready.emit(analysis)

        if not observation.valid:
            self.status_changed.emit("error", observation.error or "Invalid board")
        elif observation.error:
            self.status_changed.emit("error", observation.error)
        elif result.forced:
            self.status_changed.emit("watching", "Forced analysis")
        elif not result.is_my_turn:
            self.status_changed.emit("watching", "Waiting for opponent")
        elif not result.suggestions:
            self.status_changed.emit("watching", "No legal moves / game over")
        else:
            self.status_changed.emit("watching", "Watching the board")
