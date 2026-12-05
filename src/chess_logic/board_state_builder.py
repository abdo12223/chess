"""Build a python-chess board from 64 square predictions.

The predictions are in screen reading order (top-left to bottom-right). The
orientation decides how that reading order maps to chess ranks and files.
"""

from __future__ import annotations

import chess

PIECE_MAPPING = {
    "w_P": "P",
    "w_N": "N",
    "w_B": "B",
    "w_R": "R",
    "w_Q": "Q",
    "w_K": "K",
    "b_p": "p",
    "b_n": "n",
    "b_b": "b",
    "b_r": "r",
    "b_q": "q",
    "b_k": "k",
}

_STATUS_MESSAGES = (
    (chess.STATUS_NO_WHITE_KING, "White king is missing"),
    (chess.STATUS_NO_BLACK_KING, "Black king is missing"),
    (chess.STATUS_TOO_MANY_KINGS, "Too many kings"),
    (chess.STATUS_TOO_MANY_WHITE_PAWNS, "Too many white pawns"),
    (chess.STATUS_TOO_MANY_BLACK_PAWNS, "Too many black pawns"),
    (chess.STATUS_PAWNS_ON_BACKRANK, "Pawns on the back rank"),
    (chess.STATUS_TOO_MANY_WHITE_PIECES, "Too many white pieces"),
    (chess.STATUS_TOO_MANY_BLACK_PIECES, "Too many black pieces"),
    (chess.STATUS_BAD_CASTLING_RIGHTS, "Bad castling rights"),
    (chess.STATUS_INVALID_EP_SQUARE, "Invalid en-passant square"),
    (chess.STATUS_OPPOSITE_CHECK, "The side not to move is in check"),
    (chess.STATUS_EMPTY, "The board is empty"),
    (chess.STATUS_IMPOSSIBLE_CHECK, "Impossible check position"),
)


def describe_status(status: int) -> str:
    if status == chess.STATUS_VALID:
        return ""
    messages = [message for flag, message in _STATUS_MESSAGES if status & flag]
    return ", ".join(messages) if messages else f"Invalid position (status {status})"


def infer_castling_rights(board: chess.Board) -> str:
    """Best-effort castling rights from king and rook home squares.

    A screenshot cannot tell whether a king or rook moved and came back. This
    heuristic is right for the vast majority of positions and can be
    overridden by the caller.
    """
    rights = ""
    white_king = board.piece_at(chess.E1)
    if white_king == chess.Piece(chess.KING, chess.WHITE):
        if board.piece_at(chess.H1) == chess.Piece(chess.ROOK, chess.WHITE):
            rights += "K"
        if board.piece_at(chess.A1) == chess.Piece(chess.ROOK, chess.WHITE):
            rights += "Q"

    black_king = board.piece_at(chess.E8)
    if black_king == chess.Piece(chess.KING, chess.BLACK):
        if board.piece_at(chess.H8) == chess.Piece(chess.ROOK, chess.BLACK):
            rights += "k"
        if board.piece_at(chess.A8) == chess.Piece(chess.ROOK, chess.BLACK):
            rights += "q"
    return rights


class BoardStateBuilder:
    def __init__(self) -> None:
        self.piece_mapping = dict(PIECE_MAPPING)

    def build_board(
        self,
        predictions: list,
        turn: bool = chess.WHITE,
        orientation: str = "white",
        castling: str | None = None,
        en_passant: str | None = None,
        halfmove_clock: int = 0,
        fullmove_number: int = 1,
    ) -> chess.Board:
        if len(predictions) != 64:
            raise ValueError("Predictions must contain 64 squares")
        if orientation not in ("white", "black"):
            raise ValueError("orientation must be 'white' or 'black'")

        board = chess.Board(None)
        board.turn = bool(turn)
        board.halfmove_clock = max(0, int(halfmove_clock))
        board.fullmove_number = max(1, int(fullmove_number))

        for index, item in enumerate(predictions):
            label = getattr(item, "label", item)
            if label == "empty":
                continue
            if label not in self.piece_mapping:
                raise ValueError(f"Unknown piece label: {label}")

            row, col = divmod(index, 8)
            if orientation == "white":
                file_index = col
                rank_index = 7 - row
            else:
                file_index = 7 - col
                rank_index = row

            square = chess.square(file_index, rank_index)
            board.set_piece_at(
                square, chess.Piece.from_symbol(self.piece_mapping[label])
            )

        if castling is None:
            board.castling_rights = chess.BB_EMPTY
            board.castling_rights = self._castling_bits(infer_castling_rights(board))
        else:
            board.castling_rights = self._castling_bits(castling)

        if en_passant:
            try:
                board.ep_square = chess.parse_square(en_passant)
            except ValueError as exc:
                raise ValueError(f"Invalid en-passant square: {en_passant}") from exc
        else:
            board.ep_square = None

        return board

    @staticmethod
    def _castling_bits(castling: str) -> int:
        castling = castling.strip()
        if castling in ("", "-"):
            return 0
        bits = 0
        for char in castling:
            if char == "K":
                bits |= chess.BB_H1
            elif char == "Q":
                bits |= chess.BB_A1
            elif char == "k":
                bits |= chess.BB_H8
            elif char == "q":
                bits |= chess.BB_A8
            else:
                raise ValueError(f"Invalid castling character: {char!r}")
        return bits

    def is_valid_board(self, board: chess.Board) -> bool:
        return board.is_valid()

    def get_board_fen(self, board: chess.Board) -> str:
        """Placement-only FEN (kept for compatibility)."""
        return board.board_fen()

    def get_fen(self, board: chess.Board) -> str:
        """Full FEN including side to move, castling, en passant and clocks."""
        return board.fen()
