import chess

from .state_manager import State_Manager


class ChessEngine:
    def __init__(self):
        self.state = State_Manager()

    def get_legal_moves(self) -> list:
        return self.state.get_legal_moves()

    def make_move(self, move_uci: str) -> bool:
        return self.state.make_move(move_uci)

    def get_fen(self) -> str:
        return self.state.get_fen()

    def get_turn(self) -> chess.Color:
        return self.state.get_turn()

    def get_game_status(self) -> str:
        return self.state.get_game_status()

    def get_result(self) -> str:
        return self.state.get_result()

    def load_fen(self, fen: str):
        return self.state.load_fen(fen)

    def reset_board(self) -> None:
        self.state.reset_board()
