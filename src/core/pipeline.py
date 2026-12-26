"""UI-agnostic processing pipeline: split -> predict -> FEN -> engine."""

from __future__ import annotations

import logging
import time
from collections.abc import Sequence

import chess
import numpy as np

from src.chess_logic.board_state_builder import BoardStateBuilder, describe_status
from src.chess_logic.turn_detection import TurnTracker
from src.core.types import (
    AnalysisContext,
    BoardObservation,
    MoveSuggestion,
    PipelineResult,
    SquarePrediction,
)
from src.ml.predictor import PiecePredictor
from src.vision.board_splitter import BoardSplitter

logger = logging.getLogger(__name__)


class AnalysisPipeline:
    def __init__(
        self,
        predictor: PiecePredictor,
        engine,
        *,
        builder: BoardStateBuilder | None = None,
        splitter: BoardSplitter | None = None,
    ) -> None:
        self.predictor = predictor
        self.engine = engine
        self.builder = builder or BoardStateBuilder()
        self.splitter = splitter or BoardSplitter()

    def analyze(
        self,
        frame_bgr: np.ndarray,
        context: AnalysisContext,
        *,
        cache: dict[str, list[MoveSuggestion]] | None = None,
        turn_tracker: TurnTracker | None = None,
        force: bool = False,
    ) -> PipelineResult:
        started = time.perf_counter()

        squares = self.splitter.split(frame_bgr)
        split_done = time.perf_counter()

        predictions = self.predictor.predict(squares)
        if len(predictions) != 64:
            raise ValueError(
                f"predictor returned {len(predictions)} squares, expected 64"
            )
        predict_done = time.perf_counter()

        observation = self._build_observation(predictions, context, turn_tracker)
        suggestions: list[MoveSuggestion] = []
        engine_done = predict_done

        if observation.valid and observation.board is not None:
            board = self._analysis_board(observation.board, turn_tracker, force=force)
            if board is not observation.board:
                observation.board = board
                observation.fen = board.fen()
                observation.is_my_turn = (
                    turn_tracker is not None
                    and board.turn == turn_tracker.my_color
                )

            # Cache by piece placement, side to move, and castling rights so
            # identical piece layouts with different turns or castling states
            # never collide. Forced analyses that fall back to the inferred side
            # must not poison the cache.
            cacheable = turn_tracker is None or board.turn == turn_tracker.my_color
            turn_token = "w" if board.turn == chess.WHITE else "b"
            cache_key = f"{board.board_fen()} {turn_token} {board.castling_xfen()}"
            analyse = force or observation.is_my_turn
            if analyse:
                try:
                    if cache is not None and cacheable and cache_key in cache:
                        suggestions = cache[cache_key]
                    else:
                        suggestions = self.engine.analyse_top_moves(
                            observation.fen,
                            multipv=context.multipv,
                            time_limit=context.time_limit,
                            depth=context.depth or None,
                        )
                        if cache is not None and cacheable:
                            cache[cache_key] = suggestions
                except Exception as exc:
                    logger.exception("Engine analysis failed")
                    observation.error = f"Engine error: {exc}"
            engine_done = time.perf_counter()

        return PipelineResult(
            observation=observation,
            suggestions=suggestions,
            split_ms=int((split_done - started) * 1000),
            predict_ms=int((predict_done - split_done) * 1000),
            engine_ms=int((engine_done - predict_done) * 1000),
            is_my_turn=observation.is_my_turn,
            forced=force,
        )

    @staticmethod
    def _analysis_board(
        board: chess.Board,
        turn_tracker: TurnTracker | None,
        *,
        force: bool,
    ) -> chess.Board:
        """Return the board to analyse, applying a forced my-turn override."""
        if not force or turn_tracker is None:
            return board

        forced = board.copy()
        forced.turn = turn_tracker.my_color
        if forced.is_valid():
            return forced

        # Forcing my turn can make the position illegal (for example when the
        # opponent is in check). Analyse the inferred position instead so the
        # engine still receives a valid board.
        logger.info(
            "Forced analysis cannot use my turn for %s (%s); using inferred side",
            board.fen(),
            describe_status(forced.status()),
        )
        return board

    def _build_observation(
        self,
        predictions: Sequence[SquarePrediction],
        context: AnalysisContext,
        turn_tracker: TurnTracker | None = None,
    ) -> BoardObservation:
        confidence = min(
            (prediction.confidence for prediction in predictions), default=0.0
        )
        try:
            board = self.builder.build_board(
                list(predictions),
                turn=context.turn,
                orientation=context.orientation,
                castling=context.castling,
                en_passant=context.en_passant,
            )
        except Exception as exc:  # noqa: BLE001 - malformed detections are normal
            return BoardObservation(
                predictions=list(predictions),
                fen="",
                valid=False,
                confidence=confidence,
                error=str(exc),
                board=None,
            )

        is_my_turn = True
        if turn_tracker is not None:
            decision = turn_tracker.update(board.fen(), turn_hint=context.turn)
            board.turn = decision.side_to_move
            is_my_turn = decision.is_my_turn

        valid = board.is_valid()
        error = "" if valid else describe_status(board.status())
        return BoardObservation(
            predictions=list(predictions),
            fen=board.fen(),
            valid=valid,
            confidence=confidence,
            error=error,
            board=board,
            is_my_turn=is_my_turn,
        )


def side_to_move(value: str) -> bool:
    return chess.WHITE if str(value).lower() == "white" else chess.BLACK
