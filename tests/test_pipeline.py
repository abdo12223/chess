import chess

from src.core.pipeline import AnalysisPipeline
from src.core.types import AnalysisContext
from src.core.worker import MockEngine
from src.ml.predictor import MockPiecePredictor
from src.utils.platform.capture import MockCapture
from src.vision.board_splitter import BoardSplitter


def test_pipeline_runs_end_to_end_with_mocks():
    capture = MockCapture(size=512)
    pipeline = AnalysisPipeline(
        MockPiecePredictor(),
        MockEngine(),
        splitter=BoardSplitter(inset_ratio=0.0),
    )
    result = pipeline.analyze(
        capture.capture((0, 0, 512, 512)),
        AnalysisContext(turn=chess.WHITE, orientation="white"),
    )

    assert result.observation.valid
    assert result.observation.fen == chess.STARTING_FEN
    assert len(result.suggestions) == 3
    assert result.split_ms >= 0
    assert result.predict_ms >= 0
    assert result.engine_ms >= 0


def test_pipeline_cache_avoids_second_engine_call():
    class CountingEngine(MockEngine):
        def __init__(self):
            self.calls = 0

        def analyse_top_moves(self, fen, **kwargs):
            self.calls += 1
            return super().analyse_top_moves(fen, **kwargs)

    engine = CountingEngine()
    pipeline = AnalysisPipeline(MockPiecePredictor(), engine)
    frame = MockCapture(size=512).capture((0, 0, 512, 512))
    context = AnalysisContext(turn=chess.WHITE, orientation="white")
    cache = {}

    pipeline.analyze(frame, context, cache=cache)
    pipeline.analyze(frame, context, cache=cache)

    assert engine.calls == 1
