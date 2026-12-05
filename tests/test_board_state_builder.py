import chess

from src.chess_logic.board_state_builder import BoardStateBuilder, describe_status
from src.ml.predictor import STARTING_LABELS


def _prediction_objects(labels):
    return [
        type("Prediction", (), {"label": label, "confidence": 0.99})()
        for label in labels
    ]


def test_starting_position_matches_standard_fen():
    board = BoardStateBuilder().build_board(
        _prediction_objects(STARTING_LABELS),
        turn=chess.WHITE,
        orientation="white",
    )
    assert board.fen() == chess.STARTING_FEN
    assert board.is_valid()


def test_turn_and_clocks_are_preserved():
    board = BoardStateBuilder().build_board(
        _prediction_objects(STARTING_LABELS),
        turn=chess.BLACK,
        castling="KQkq",
        halfmove_clock=5,
        fullmove_number=12,
    )
    assert board.turn == chess.BLACK
    assert board.halfmove_clock == 5
    assert board.fullmove_number == 12


def test_black_orientation_maps_top_row_to_rank_one():
    labels = ["empty"] * 64
    labels[3] = "w_K"  # e1 at row 0, col 3
    labels[59] = "b_k"  # e8 at row 7, col 3

    board = BoardStateBuilder().build_board(
        labels,
        orientation="black",
        castling="",
    )

    assert board.piece_at(chess.E1) == chess.Piece(chess.KING, chess.WHITE)
    assert board.piece_at(chess.E8) == chess.Piece(chess.KING, chess.BLACK)


def test_invalid_position_is_reported():
    board = BoardStateBuilder().build_board(["empty"] * 64, castling="")
    assert not board.is_valid()
    message = describe_status(board.status())
    assert "king" in message.lower()


def test_unknown_label_raises():
    labels = list(STARTING_LABELS)
    labels[0] = "dragon"
    try:
        BoardStateBuilder().build_board(labels, castling="")
    except ValueError as exc:
        assert "dragon" in str(exc)
    else:
        raise AssertionError("expected ValueError")
