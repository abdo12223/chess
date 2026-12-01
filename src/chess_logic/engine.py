
from .state_manager import State_Manager


class ChessEngine:

    def __init__(self):
        self.state = State_Manager()

    def get_legal_moves(self):
        return self.state.get_legal_moves()

    def make_move(self, move_uci):
        return self.state.make_move(move_uci)

    def get_fen(self):
        return self.state.get_fen()

    def get_turn(self):
        return self.state.get_turn()

    def get_game_status(self):
        return self.state.get_game_status()

    def get_result(self):
        return self.state.get_result()

    def load_fen(self, fen):
        return self.state.load_fen(fen)

    def reset_board(self):
        self.state.reset_board()
