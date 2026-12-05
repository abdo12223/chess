import chess
import chess.engine
from pathlib import Path

class StockfishEngine:
    def __init__(self, engine_path=None):
        if engine_path is None:
            engine_path = (
                Path(__file__).resolve().parents[2]
                / "assets"
                / "engines"
                / "stockfish.exe"
            )
        
        self.engine_path = Path(engine_path)
        self.engine = None


    def start(self) -> None:
        if not self.engine_path.is_file():
            raise FileNotFoundError("Stockfish engine not found")
        
        self.engine = chess.engine.SimpleEngine.popen_uci(
            str(self.engine_path)
        )


    def analyse_position(self, fen, depth=15) -> dict | None:
        if self.engine is None:
            raise RuntimeError("Engine is not started")
        
        board = chess.Board(fen)
        
        if not board.is_valid():
            raise ValueError("Invalid chess position")
        
        info = self.engine.analyse(
            board,
            chess.engine.Limit(depth=depth)
        )
        
        if "pv" not in info or not info["pv"]:
            return None
        
        best_move = info["pv"][0].uci()
        score = info["score"].pov(board.turn)
        evaluation = score.score(mate_score=100000)
        mate = score.mate()
        
        return {
            "best_move": best_move,
            "evaluation": evaluation,
            "mate": mate,
            "depth": info["depth"]
        }


    def stop(self) -> None:
        if self.engine is not None:
            self.engine.quit()
            self.engine = None
