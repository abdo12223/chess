import chess

class BoardStateBuilder:
    def __init__(self):
        self.piece_mapping = {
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
            "b_k": "k"
        }


    def build_board(self, predictions: list, turn=chess.WHITE) -> chess.Board:
        if len(predictions) != 64:
            raise ValueError("Predictions must contain 64 squares")
        
        board = chess.Board(None)
        board.turn = turn
        
        for index, label in enumerate(predictions):
            row = index // 8
            col = index % 8
            if label == "empty":
                continue
            if label not in self.piece_mapping:
                raise ValueError(f"Unknown piece label: {label}")
            symbol = self.piece_mapping[label]
            piece = chess.Piece.from_symbol(symbol)
            square = chess.square(col, 7 - row)
            board.set_piece_at(square, piece)
        return board


    def is_valid_board(self, board: chess.Board) -> bool:
        return board.is_valid()


    def get_board_fen(self, board: chess.Board) -> str:
        return board.board_fen()
