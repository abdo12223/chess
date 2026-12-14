"""Tests for turn inference from successive board placements."""

import chess

from src.chess_logic.turn_detection import (
    REASON_AMBIGUOUS,
    REASON_FIRST_POSITION,
    REASON_OPPONENT_MOVED,
    REASON_OWN_MOVE,
    REASON_RELIABLE_TURN,
    REASON_UNCHANGED,
    TurnTracker,
)


def _after(*moves: str) -> str:
    """Return the FEN after playing *moves* from the starting position."""
    board = chess.Board()
    for move in moves:
        board.push_san(move)
    return board.fen()


def test_opponent_just_moved_is_my_turn() -> None:
    tracker = TurnTracker("white", initial_turn=chess.BLACK)
    tracker.update(_after("e4"))

    decision = tracker.update(_after("e4", "e5"))

    assert decision.side_to_move == chess.WHITE
    assert decision.is_my_turn is True
    assert decision.reason == REASON_OPPONENT_MOVED


def test_i_just_moved_is_not_my_turn() -> None:
    tracker = TurnTracker("white", initial_turn=chess.WHITE)
    tracker.update(chess.STARTING_FEN)

    decision = tracker.update(_after("e4"))

    assert decision.side_to_move == chess.BLACK
    assert decision.is_my_turn is False
    assert decision.reason == REASON_OWN_MOVE


def test_no_change_keeps_the_inferred_side() -> None:
    tracker = TurnTracker("white", initial_turn=chess.BLACK)
    first = tracker.update(_after("e4"))

    decision = tracker.update(_after("e4"))

    assert decision.reason == REASON_UNCHANGED
    assert decision.side_to_move == first.side_to_move == chess.BLACK
    assert decision.placement_fen == first.placement_fen


def test_illegal_or_ambiguous_change_falls_back_to_my_turn() -> None:
    tracker = TurnTracker("white", initial_turn=chess.BLACK)
    seed = tracker.update(chess.STARTING_FEN)
    assert seed.side_to_move == chess.BLACK

    # The e2 pawn simply vanished, which no single legal move can explain.
    broken = chess.Board()
    broken.remove_piece_at(chess.E2)

    decision = tracker.update(broken.fen())

    assert decision.reason == REASON_AMBIGUOUS
    assert decision.side_to_move == chess.WHITE
    assert decision.is_my_turn is True


def test_playing_as_black_after_opponent_moves_is_my_turn() -> None:
    tracker = TurnTracker("black", initial_turn=chess.WHITE)
    tracker.update(chess.STARTING_FEN)

    decision = tracker.update(_after("e4"))

    assert decision.side_to_move == chess.BLACK
    assert decision.is_my_turn is True
    assert decision.reason == REASON_OPPONENT_MOVED


def test_playing_as_black_after_my_move_is_not_my_turn() -> None:
    tracker = TurnTracker("black", initial_turn=chess.BLACK)
    tracker.update(_after("e4"))

    decision = tracker.update(_after("e4", "e5"))

    assert decision.side_to_move == chess.WHITE
    assert decision.is_my_turn is False
    assert decision.reason == REASON_OWN_MOVE


def test_first_position_without_previous_uses_fen_turn() -> None:
    decision = TurnTracker("white").update(chess.STARTING_FEN)

    assert decision.reason == REASON_FIRST_POSITION
    assert decision.side_to_move == chess.WHITE
    assert decision.is_my_turn is True


def test_first_position_uses_configured_seed() -> None:
    decision = TurnTracker("white", initial_turn=chess.BLACK).update(
        chess.STARTING_FEN
    )

    assert decision.reason == REASON_FIRST_POSITION
    assert decision.side_to_move == chess.BLACK
    assert decision.is_my_turn is False


def test_reliable_turn_field_is_used() -> None:
    tracker = TurnTracker("white", initial_turn=chess.WHITE)
    tracker.update(chess.STARTING_FEN)

    # Two plies changed at once; only the FEN field can resolve this.
    decision = tracker.update(_after("e4", "e5"), reliable_turn=True)

    assert decision.reason == REASON_RELIABLE_TURN
    assert decision.side_to_move == chess.WHITE
