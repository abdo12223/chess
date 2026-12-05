"""Piece-classifier inference interfaces.

The UI and pipeline only depend on ``PiecePredictor.predict()``. Until a
trained checkpoint exists, ``MockPiecePredictor`` returns the starting
position so the whole application can be developed and tested.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

import numpy as np
import torch

from src.core.types import SquarePrediction
from src.ml.labels import CLASS_NAMES
from src.ml.transforms import get_eval_transforms, preprocess_squares

STARTING_LABELS: tuple[str, ...] = (
    # rank 8: black back rank
    "b_r",
    "b_n",
    "b_b",
    "b_q",
    "b_k",
    "b_b",
    "b_n",
    "b_r",
    # rank 7: black pawns
    *(["b_p"] * 8),
    # ranks 6..3: empty
    *(["empty"] * 32),
    # rank 2: white pawns
    *(["w_P"] * 8),
    # rank 1: white back rank
    "w_R",
    "w_N",
    "w_B",
    "w_Q",
    "w_K",
    "w_B",
    "w_N",
    "w_R",
)


class PiecePredictor(Protocol):
    name: str

    def predict(self, squares_bgr: Sequence[np.ndarray]) -> list[SquarePrediction]: ...


class MockPiecePredictor:
    """Return a fixed board. Useful before a real checkpoint is available."""

    name = "Mock model"

    def __init__(
        self, labels: Sequence[str] | None = None, confidence: float = 0.99
    ) -> None:
        self._labels = list(labels) if labels is not None else list(STARTING_LABELS)
        if len(self._labels) != 64:
            raise ValueError("a board must contain exactly 64 labels")
        allowed = set(CLASS_NAMES) | {"empty"}
        unknown = sorted(set(self._labels) - allowed)
        if unknown:
            raise ValueError(f"unknown labels: {unknown}")
        self._confidence = float(confidence)

    def predict(self, squares_bgr: Sequence[np.ndarray]) -> list[SquarePrediction]:
        if len(squares_bgr) != 64:
            raise ValueError(f"expected 64 squares, got {len(squares_bgr)}")
        return [SquarePrediction(label, self._confidence) for label in self._labels]


class TorchPiecePredictor:
    """Wrap a trained classifier and the shared evaluation transform.

    The checkpoint loader will be added when the training pipeline produces a
    checkpoint. The class itself is usable with any model that accepts a
    (N, 3, 64, 64) batch and returns (N, NUM_CLASSES) logits.
    """

    def __init__(
        self,
        model: torch.nn.Module,
        *,
        class_names: Sequence[str] = CLASS_NAMES,
        device: str | torch.device | None = None,
        transform=None,
    ) -> None:
        if device is None:
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = torch.device(device)
        self.model = model.to(self.device).eval()
        self.class_names = tuple(class_names)
        self.transform = transform or get_eval_transforms()
        self.name = "Torch model"

    @torch.inference_mode()
    def predict(self, squares_bgr: Sequence[np.ndarray]) -> list[SquarePrediction]:
        if len(squares_bgr) != 64:
            raise ValueError(f"expected 64 squares, got {len(squares_bgr)}")
        batch = preprocess_squares(squares_bgr, self.transform).to(self.device)
        logits = self.model(batch)
        probabilities = torch.softmax(logits, dim=1)
        confidences, indices = probabilities.max(dim=1)
        return [
            SquarePrediction(self.class_names[int(index)], float(confidence))
            for confidence, index in zip(confidences, indices)
        ]
