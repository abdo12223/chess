"""Stockfish integration with MultiPV support."""

from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path

import chess
import chess.engine

from src.config.settings import ENGINE_DIR
from src.core.types import MoveSuggestion

logger = logging.getLogger(__name__)


def _is_windows() -> bool:
    return os.name == "nt"


def _is_engine_file(path: Path) -> bool:
    """Check that a path is a usable engine binary for this platform."""
    if not path.is_file():
        return False
    if _is_windows():
        # Avoid picking the Linux/macOS binary from a mixed download folder.
        return path.suffix.lower() == ".exe"
    return path.suffix.lower() != ".exe" and os.access(path, os.X_OK)


def find_engine_path(explicit: str | Path | None = None) -> Path | None:
    if explicit:
        path = Path(explicit)
        return path if _is_engine_file(path) else None

    names = (
        ("stockfish.exe", "stockfish")
        if _is_windows()
        else ("stockfish", "stockfish.exe")
    )
    for name in names:
        candidate = ENGINE_DIR / name
        if _is_engine_file(candidate):
            return candidate

    # Release archives use names such as stockfish-ubuntu-x86-64-avx2.
    for candidate in sorted(ENGINE_DIR.glob("stockfish*")):
        if _is_engine_file(candidate):
            return candidate

    found = shutil.which("stockfish")
    return Path(found) if found else None


class StockfishEngine:
    def __init__(
        self,
        engine_path: str | Path | None = None,
        *,
        multipv: int = 3,
        time_limit: float = 1.5,
        threads: int | None = None,
        hash_mb: int = 128,
    ) -> None:
        self.engine_path = find_engine_path(engine_path)
        self.multipv = max(1, int(multipv))
        self.time_limit = max(0.1, float(time_limit))
        self.threads = threads
        self.hash_mb = hash_mb
        self.engine: chess.engine.SimpleEngine | None = None
        self.name = "Stockfish"

    @property
    def available(self) -> bool:
        return self.engine_path is not None and _is_engine_file(self.engine_path)

    def start(self) -> None:
        if not self.available:
            raise FileNotFoundError(
                "Stockfish executable not found. Put a stockfish binary in "
                "assets/engines/ or install stockfish on PATH."
            )

        self.engine = chess.engine.SimpleEngine.popen_uci([str(self.engine_path)])
        options: dict[str, object] = {"Hash": self.hash_mb}
        if self.threads is not None:
            options["Threads"] = self.threads
        try:
            self.engine.configure(options)
        except chess.engine.EngineError:
            logger.warning("Could not apply all Stockfish options: %s", options)

        engine_id = self.engine.id
        self.name = str(engine_id.get("name") or "Stockfish")
        logger.info("Stockfish started: %s", self.name)

    def analyse_top_moves(
        self,
        fen: str,
        *,
        multipv: int | None = None,
        time_limit: float | None = None,
        depth: int | None = None,
    ) -> list[MoveSuggestion]:
        if self.engine is None:
            raise RuntimeError("Engine is not started")

        board = chess.Board(fen)
        if not board.is_valid():
            raise ValueError("Invalid chess position")

        lines = max(1, int(multipv if multipv is not None else self.multipv))
        if depth is not None and depth > 0:
            limit = chess.engine.Limit(depth=int(depth))
        else:
            limit = chess.engine.Limit(
                time=max(0.1, float(time_limit or self.time_limit))
            )

        try:
            infos = self.engine.analyse(board, limit, multipv=lines)
        except chess.engine.EngineTerminatedError:
            logger.warning("Stockfish terminated unexpectedly; restarting engine")
            self.stop()
            self.start()
            if self.engine is None:
                raise RuntimeError("Engine restart failed")
            infos = self.engine.analyse(board, limit, multipv=lines)
        if isinstance(infos, dict):
            infos = [infos]

        suggestions: list[MoveSuggestion] = []
        for rank, info in enumerate(infos[:lines], start=1):
            pv = list(info.get("pv") or [])
            if not pv:
                continue
            best = pv[0]
            try:
                san = board.san(best)
            except (ValueError, AssertionError):
                san = best.uci()

            score = info.get("score")
            score_cp: int | None = None
            mate: int | None = None
            if score is not None:
                pov = score.pov(board.turn)
                score_cp = pov.score(mate_score=100000)
                mate = pov.mate()

            suggestions.append(
                MoveSuggestion(
                    rank=rank,
                    uci=best.uci(),
                    san=san,
                    score_cp=score_cp,
                    mate=mate,
                    pv=[move.uci() for move in pv],
                    depth=int(info.get("depth") or 0),
                )
            )

        return suggestions

    def analyse_position(self, fen: str, depth: int = 15) -> dict | None:
        """Backward-compatible single best-move helper."""
        suggestions = self.analyse_top_moves(fen, multipv=1, depth=depth)
        if not suggestions:
            return None
        best = suggestions[0]
        return {
            "best_move": best.uci,
            "evaluation": best.score_cp,
            "mate": best.mate,
            "depth": best.depth,
        }

    def stop(self) -> None:
        if self.engine is not None:
            try:
                self.engine.quit()
            except Exception:
                logger.debug("Stockfish did not shut down cleanly", exc_info=True)
            finally:
                self.engine = None
