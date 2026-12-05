"""UI-agnostic processing pipeline: split -> predict -> FEN -> engine."""

from __future__ import annotations

import logging
import time
from collections.abc import Sequence

import chess
import numpy as np

from src.chess_logic.board_state_builder import BoardStateBuilder, describe_status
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

        observation = self._build_observation(predictions, context)
        suggestions: list[MoveSuggestion] = []
        engine_done = predict_done

        if observation.valid:
            try:
                if cache is not None and observation.fen in cache:
                    suggestions = cache[observation.fen]
                else:
                    suggestions = self.engine.analyse_top_moves(
                        observation.fen,
                        multipv=context.multipv,
                        time_limit=context.time_limit,
                        depth=context.depth or None,
                    )
                    if cache is not None:
                        cache[observation.fen] = suggestions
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
        )

    def _build_observation(
        self,
        predictions: Sequence[SquarePrediction],
        context: AnalysisContext,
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

        valid = board.is_valid()
        error = "" if valid else describe_status(board.status())
        return BoardObservation(
            predictions=list(predictions),
            fen=board.fen(),
            valid=valid,
            confidence=confidence,
            error=error,
            board=board,
        )


def side_to_move(value: str) -> bool:
    return chess.WHITE if str(value).lower() == "white" else chess.BLACK
