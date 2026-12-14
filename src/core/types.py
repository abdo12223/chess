"""Shared data types passed between the UI, worker, vision and engine layers."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum

import chess


class AppState(str, Enum):
    IDLE = "idle"
    CALIBRATING = "calibrating"
    WATCHING = "watching"
    ANALYSING = "analysing"
    ERROR = "error"


@dataclass(frozen=True)
class SquarePrediction:
    label: str
    confidence: float


@dataclass
class BoardObservation:
    predictions: list[SquarePrediction]
    fen: str
    valid: bool
    confidence: float
    error: str = ""
    board: chess.Board | None = None
    is_my_turn: bool = True
    timestamp: float = field(default_factory=time.time)


@dataclass
class MoveSuggestion:
    rank: int
    uci: str
    san: str
    score_cp: int | None = None
    mate: int | None = None
    pv: list[str] = field(default_factory=list)
    depth: int = 0


@dataclass
class AnalysisResult:
    fen: str
    suggestions: list[MoveSuggestion] = field(default_factory=list)
    depth: int = 0
    elapsed_ms: int = 0
    capture_ms: int = 0
    split_ms: int = 0
    predict_ms: int = 0
    engine_ms: int = 0
    confidence: float = 0.0
    engine_name: str = ""
    is_my_turn: bool = True
    forced: bool = False


@dataclass
class AnalysisContext:
    turn: bool = chess.WHITE
    orientation: str = "white"
    castling: str | None = None
    en_passant: str | None = None
    multipv: int = 3
    time_limit: float = 1.5
    depth: int = 0


@dataclass
class PipelineResult:
    observation: BoardObservation
    suggestions: list[MoveSuggestion]
    split_ms: int = 0
    predict_ms: int = 0
    engine_ms: int = 0
    is_my_turn: bool = True
    forced: bool = False
