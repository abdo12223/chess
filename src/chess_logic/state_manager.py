import chess

class State_Manager():
    def __init__(self):
        self.board=chess.Board()


    def getBoard(self):
        return self.board


    def get_legal_moves(self):
        moves = []
        for move in self.board.legal_moves:
            moves.append(move.uci())
        return moves


    def get_fen(self):
        return self.board.fen()


    def get_turn(self):
        return "White" if self.board.turn == chess.WHITE else "Black"


    def make_move(self, move_uci):
        try:
            move = chess.Move.from_uci(move_uci)
        except (ValueError, TypeError):
            return False
        
        if move not in self.board.legal_moves:
            return False
        
        self.board.push(move)
        return True


    def get_game_status(self):
        if self.board.is_checkmate():
            return "Checkmate"
        
        if self.board.is_stalemate():
            return "Stalemate"
        
        if self.board.is_insufficient_material():
            return "Draw - Insufficient Material"
        
        if self.board.is_check():
            return "Check"
        
        if self.board.is_game_over(claim_draw=True):
            return "Game Over"
        
        return "Playing"


    def get_result(self):
        return self.board.result(claim_draw=True)


    def load_fen(self, fen):
        try:
            board = chess.Board(fen)
        except (ValueError, TypeError):
            return False
        if not board.is_valid():
            return False
        self.board = board
        return True


    def reset_board(self):
        self.board.reset()
