"""Piece-classifier inference interfaces.

The UI and pipeline only depend on ``PiecePredictor.predict()``. Until a
trained checkpoint exists, ``MockPiecePredictor`` returns the starting
position so the whole application can be developed and tested.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Protocol

import numpy as np
import torch

from src.core.types import SquarePrediction
from src.ml.labels import CLASS_NAMES
from src.ml.model import build_chess_resnet18
from src.ml.transforms import (
    IMAGENET_MEAN,
    IMAGENET_STD,
    get_eval_transforms,
    preprocess_squares,
)

logger = logging.getLogger(__name__)

LEGACY_IMG_SIZE = 128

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

    The model accepts an (N, 3, H, W) batch and returns (N, NUM_CLASSES)
    logits. ``from_checkpoint`` also restores the preprocessing metadata.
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

    @classmethod
    def from_checkpoint(
        cls,
        checkpoint_path: str | Path,
        *,
        img_size: int | None = None,
        mean: Sequence[float] | None = None,
        std: Sequence[float] | None = None,
        device: str | torch.device | None = None,
    ) -> "TorchPiecePredictor":
        """Load a ResNet-18 checkpoint, warning when legacy metadata is absent.

        Explicit preprocessing overrides take precedence over checkpoint
        metadata, which takes precedence over the legacy notebook defaults.
        """
        path = Path(checkpoint_path).expanduser()
        if not path.is_file():
            raise FileNotFoundError(path)

        checkpoint = torch.load(path, map_location="cpu", weights_only=True)
        if not isinstance(checkpoint, Mapping):
            raise ValueError("checkpoint must be a mapping")

        stored_classes = checkpoint.get("classes")
        if stored_classes is None or list(stored_classes) != list(CLASS_NAMES):
            raise ValueError(
                "checkpoint classes must match CLASS_NAMES in the same order"
            )

        metadata = checkpoint.get("metadata", {})
        if not isinstance(metadata, Mapping):
            metadata = {}

        def value(key: str):
            if key in checkpoint:
                return checkpoint[key]
            return metadata.get(key)

        def resolved(key: str, override, default):
            if override is not None:
                return override
            stored = value(key)
            if stored is not None:
                return stored
            logger.warning(
                "Checkpoint %s has no %r metadata; using legacy default %r",
                path,
                key,
                default,
            )
            return default

        architecture = resolved("arch", None, "resnet18")
        if str(architecture).lower().replace("-", "") not in {
            "resnet18",
            "torchvision.models.resnet18",
        }:
            raise ValueError(f"unsupported checkpoint architecture: {architecture!r}")

        resolved_img_size = int(resolved("img_size", img_size, LEGACY_IMG_SIZE))
        resolved_mean = tuple(resolved("mean", mean, IMAGENET_MEAN))
        resolved_std = tuple(resolved("std", std, IMAGENET_STD))
        if resolved_img_size <= 0:
            raise ValueError("img_size must be positive")
        if len(resolved_mean) != 3 or len(resolved_std) != 3:
            raise ValueError("mean and std must each contain three channels")

        state_dict = checkpoint.get("model", checkpoint.get("state_dict"))
        if not isinstance(state_dict, Mapping):
            raise ValueError("checkpoint must contain a model state dictionary")
        model = build_chess_resnet18(num_classes=len(stored_classes))
        model.load_state_dict(state_dict)

        predictor = cls(
            model,
            class_names=stored_classes,
            device=device,
            transform=get_eval_transforms(
                img_size=resolved_img_size,
                mean=resolved_mean,
                std=resolved_std,
            ),
        )
        predictor.name = f"ResNet-18 ({path.name})"
        predictor.checkpoint_path = path
        predictor.img_size = resolved_img_size
        predictor.mean = resolved_mean
        predictor.std = resolved_std
        return predictor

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
