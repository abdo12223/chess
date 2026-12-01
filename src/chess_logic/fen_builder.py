
import chess


def board_to_fen(board):
    if not isinstance(board, chess.Board):
        return None

    return board.fen()


def fen_to_board(fen):
    board = chess.Board(fen)
    return board


def is_valid_fen(fen):
    try:
        board = chess.Board(fen)
        return board.is_valid()
    except (ValueError, TypeError):
        return False


def get_board_from_fen(fen):
    if is_valid_fen(fen):
        return fen_to_board(fen)

    return None
not isinstance