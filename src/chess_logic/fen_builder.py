
import chess


def board_to_fen(board):
    return board.fen()


def fen_to_board(fen):
    board = chess.Board(fen)
    return board


def is_valid_fen(fen):
    board = chess.Board(fen)
    return board.is_valid()
