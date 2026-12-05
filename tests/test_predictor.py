import numpy as np
import pytest

from src.ml.labels import CLASS_NAMES
from src.ml.predictor import STARTING_LABELS, MockPiecePredictor


def test_mock_predictor_returns_64_known_labels():
    squares = [np.zeros((10, 10, 3), dtype=np.uint8)] * 64
    predictions = MockPiecePredictor().predict(squares)
    assert len(predictions) == 64
    assert [prediction.label for prediction in predictions] == list(STARTING_LABELS)
    assert all(prediction.label in CLASS_NAMES for prediction in predictions)


def test_mock_predictor_rejects_wrong_square_count():
    with pytest.raises(ValueError):
        MockPiecePredictor().predict([])


def test_mock_predictor_rejects_unknown_labels():
    labels = list(STARTING_LABELS)
    labels[0] = "unknown"
    with pytest.raises(ValueError):
        MockPiecePredictor(labels)
