"""Turn inference from successive board placements.

The vision pipeline cannot read the side-to-move field from a screenshot, so
the FEN it builds is stamped with a configured colour. ``TurnTracker`` compares
the piece placement of consecutive observations and detects which side must
have moved by matching the change against legal chess moves.

The helper is deliberately UI-free so it can be unit-tested with FEN strings.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Final

import chess

logger = logging.getLogger(__name__)

REASON_FIRST_POSITION: Final = "first_position"
REASON_UNCHANGED: Final = "unchanged"
REASON_OWN_MOVE: Final = "own_move"
REASON_OPPONENT_MOVED: Final = "opponent_moved"
REASON_AMBIGUOUS: Final = "ambiguous"
REASON_RELIABLE_TURN: Final = "reliable_turn"


@dataclass(frozen=True)
class TurnDecision:
    """Result of inspecting one detected position."""

    side_to_move: bool
    is_my_turn: bool
    reason: str
    placement_fen: str


def color_to_turn(color: str) -> bool:
    """Map ``"white"``/``"black"`` to python-chess's boolean colour."""
    normalized = str(color).strip().lower()
    if normalized == "white":
        return chess.WHITE
    if normalized == "black":
        return chess.BLACK
    raise ValueError(f"colour must be 'white' or 'black', got {color!r}")


def placement_fen(fen: str) -> str:
    """Return only the piece-placement field of *fen*."""
    return chess.Board(fen).board_fen()


class TurnTracker:
    """Track consecutive placements and infer whose turn it is.

    ``my_color`` is the colour the user plays. ``initial_turn`` and
    ``turn_hint`` seed the very first position; when both are omitted the
    FEN's turn field is used. Each call to :meth:`update` compares against the
    previous position and returns a :class:`TurnDecision`.

    A placement change that no single legal move explains is treated as
    ambiguous: the tracker falls back to the user's turn so analysis is never
    silently withheld, and logs the decision for diagnostics.
    """

    def __init__(self, my_color: str, *, initial_turn: bool | None = None) -> None:
        self._my_turn = color_to_turn(my_color)
        self._initial_turn = initial_turn
        self._board: chess.Board | None = None

    @property
    def my_color(self) -> bool:
        """The colour this tracker treats as the user's side."""
        return self._my_turn

    @property
    def previous_placement(self) -> str | None:
        """Placement FEN of the last observed position, if any."""
        return self._board.board_fen() if self._board is not None else None

    def reset(self) -> None:
        """Forget the previous position (for example when a new game starts)."""
        self._board = None

    def update(
        self,
        fen: str,
        *,
        turn_hint: bool | None = None,
        reliable_turn: bool = False,
    ) -> TurnDecision:
        """Decide the side to move for *fen*.

        Args:
            fen: Full FEN of the detected position.
            turn_hint: Side to move to use for the first position when the
                caller knows it (for example the configured colour).
            reliable_turn: When true, trust the FEN's turn field instead of
                inferring it from the placement change.

        Returns:
            A :class:`TurnDecision` with the inferred side to move.
        """
        board = chess.Board(fen)
        placement = board.board_fen()

        if self._board is None:
            side = self._first_side(board, turn_hint)
            return self._store(board, side, REASON_FIRST_POSITION)

        if reliable_turn:
            return self._store(board, board.turn, REASON_RELIABLE_TURN)

        if placement == self._board.board_fen():
            return self._store(self._board, self._board.turn, REASON_UNCHANGED)

        white_match = self._match_move(self._board, chess.WHITE, placement)
        black_match = self._match_move(self._board, chess.BLACK, placement)

        if white_match is not None and black_match is None:
            return self._store(
                white_match,
                chess.BLACK,
                self._move_reason(mover=chess.WHITE),
            )
        if black_match is not None and white_match is None:
            return self._store(
                black_match,
                chess.WHITE,
                self._move_reason(mover=chess.BLACK),
            )

        logger.info(
            "Ambiguous turn change at %s (white match=%s, black match=%s); "
            "falling back to my turn",
            placement,
            white_match is not None,
            black_match is not None,
        )
        fallback = board.copy()
        fallback.turn = self._my_turn
        return self._store(fallback, self._my_turn, REASON_AMBIGUOUS)

    def _first_side(self, board: chess.Board, turn_hint: bool | None) -> bool:
        if turn_hint is not None:
            return turn_hint
        if self._initial_turn is not None:
            return self._initial_turn
        return board.turn

    def _move_reason(self, *, mover: bool) -> str:
        return REASON_OWN_MOVE if mover == self._my_turn else REASON_OPPONENT_MOVED

    def _store(
        self, board: chess.Board, side_to_move: bool, reason: str
    ) -> TurnDecision:
        self._board = board.copy()
        self._board.turn = side_to_move
        return TurnDecision(
            side_to_move=side_to_move,
            is_my_turn=side_to_move == self._my_turn,
            reason=reason,
            placement_fen=self._board.board_fen(),
        )

    @staticmethod
    def _match_move(
        board: chess.Board, mover: bool, target_placement: str
    ) -> chess.Board | None:
        """Return the result of the single legal *mover* move matching target.

        ``None`` means the placement change is not explained by exactly one
        legal move for that colour.
        """
        probe = board.copy()
        probe.turn = mover
        match: chess.Board | None = None
        for move in probe.legal_moves:
            probe.push(move)
            if probe.board_fen() == target_placement:
                if match is not None:
                    probe.pop()
                    return None
                match = probe.copy()
            probe.pop()
        return match
