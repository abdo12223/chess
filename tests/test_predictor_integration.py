"""Checkpoint, preprocessing and model-path integration tests."""

import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType

import numpy as np
import torch
from torch import nn

try:
    import cv2  # noqa: F401
except ImportError:
    # These tests cover model loading and controller selection, not vision ops.
    sys.modules["cv2"] = ModuleType("cv2")

from src.config.settings import ASSETS_DIR, PROJECT_ROOT
from src.config.store import AppSettings
from src.core.controller import make_predictor_factory, resolve_model_checkpoint
from src.ml.labels import CLASS_NAMES, NUM_CLASSES
from src.ml.predictor import MockPiecePredictor, TorchPiecePredictor
from src.ml.transforms import get_eval_transforms, preprocess_squares


class RecordingModel(nn.Module):
    def __init__(self):
        super().__init__()
        self.seen = None

    def forward(self, batch):
        self.seen = batch.detach().clone()
        logits = torch.zeros((len(batch), NUM_CLASSES), device=batch.device)
        logits[:, 0] = 2.0
        return logits


class TestPredictorCheckpoint(unittest.TestCase):
    def setUp(self):
        self.checkpoint = PROJECT_ROOT / "models" / "best_cnn.pt"
        if not self.checkpoint.is_file():
            self.skipTest("the project checkpoint is not present")

    def test_checkpoint_predicts_64_squares(self):
        predictor = TorchPiecePredictor.from_checkpoint(self.checkpoint, device="cpu")

        self.assertEqual(predictor.class_names, CLASS_NAMES)
        self.assertEqual(predictor.img_size, 128)
        self.assertEqual(predictor.mean, (0.485, 0.456, 0.406))
        self.assertEqual(predictor.std, (0.229, 0.224, 0.225))

        rng = np.random.default_rng(12)
        squares = [rng.integers(0, 256, (64, 64, 3), dtype=np.uint8) for _ in range(64)]
        predictions = predictor.predict(squares)
        self.assertEqual(len(predictions), 64)
        self.assertTrue(all(pred.label in CLASS_NAMES for pred in predictions))
        self.assertTrue(all(0.0 <= pred.confidence <= 1.0 for pred in predictions))

    def test_project_checkpoint_has_preprocessing_metadata(self):
        checkpoint = torch.load(self.checkpoint, map_location="cpu", weights_only=True)
        self.assertEqual(checkpoint.get("arch"), "resnet18")
        self.assertEqual(checkpoint.get("img_size"), 128)
        self.assertEqual(tuple(checkpoint.get("mean", ())), (0.485, 0.456, 0.406))
        self.assertEqual(tuple(checkpoint.get("std", ())), (0.229, 0.224, 0.225))
        self.assertEqual(list(checkpoint.get("classes", ())), list(CLASS_NAMES))

    def test_legacy_checkpoint_without_metadata_uses_documented_defaults(self):
        raw = torch.load(self.checkpoint, map_location="cpu", weights_only=True)
        with tempfile.TemporaryDirectory() as directory:
            legacy = Path(directory) / "legacy.pt"
            torch.save(
                {"model": raw["model"], "classes": raw["classes"]},
                legacy,
            )
            with self.assertLogs("src.ml.predictor", level="WARNING") as logged:
                predictor = TorchPiecePredictor.from_checkpoint(legacy, device="cpu")

        self.assertEqual(predictor.img_size, 128)
        self.assertEqual(predictor.mean, (0.485, 0.456, 0.406))
        self.assertEqual(predictor.std, (0.229, 0.224, 0.225))
        self.assertEqual(len(logged.output), 4)
        self.assertTrue(
            all("no" in message and "metadata" in message for message in logged.output)
        )

    def test_explicit_preprocessing_overrides_metadata_without_warnings(self):
        with self.assertNoLogs("src.ml.predictor", level="WARNING"):
            predictor = TorchPiecePredictor.from_checkpoint(
                self.checkpoint,
                img_size=64,
                mean=(0.5, 0.5, 0.5),
                std=(0.25, 0.25, 0.25),
                device="cpu",
            )
        self.assertEqual(predictor.img_size, 64)
        self.assertEqual(predictor.mean, (0.5, 0.5, 0.5))
        self.assertEqual(predictor.std, (0.25, 0.25, 0.25))

    def test_class_order_mismatch_is_rejected_before_model_load(self):
        with tempfile.TemporaryDirectory() as directory:
            checkpoint = Path(directory) / "bad_classes.pt"
            torch.save({"classes": list(reversed(CLASS_NAMES)), "model": {}}, checkpoint)
            with self.assertRaisesRegex(ValueError, "same order"):
                TorchPiecePredictor.from_checkpoint(checkpoint)

    def test_preprocess_uses_the_shared_rgb_eval_transform(self):
        rng = np.random.default_rng(5)
        rgb = rng.integers(0, 256, (64, 64, 3), dtype=np.uint8)
        bgr = np.ascontiguousarray(rgb[:, :, ::-1])
        squares = [bgr] * 64
        model = RecordingModel()
        predictor = TorchPiecePredictor(model, device="cpu")

        predictions = predictor.predict(squares)
        expected = preprocess_squares(squares, get_eval_transforms())

        self.assertTrue(torch.equal(model.seen, expected))
        self.assertEqual(len(predictions), 64)
        self.assertTrue(all(pred.label == CLASS_NAMES[0] for pred in predictions))


class TestControllerModelResolution(unittest.TestCase):
    def test_explicit_relative_path_is_project_relative_even_when_missing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings = AppSettings(model_path="custom/model.pt")
            path = resolve_model_checkpoint(
                settings,
                project_root=root,
                assets_dir=root / "assets",
            )
            self.assertEqual(path, root / "custom" / "model.pt")
            self.assertFalse(path.exists())

    def test_asset_default_precedes_legacy_models_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            assets = root / "assets"
            preferred = assets / "models" / "best_cnn.pt"
            legacy = root / "models" / "best_cnn.pt"
            preferred.parent.mkdir(parents=True)
            legacy.parent.mkdir(parents=True)
            preferred.touch()
            legacy.touch()

            resolved = resolve_model_checkpoint(
                AppSettings(), project_root=root, assets_dir=assets
            )
            self.assertEqual(resolved, preferred)

    def test_mock_factory_only_forces_mock_or_missing_checkpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings = AppSettings()
            no_checkpoint = make_predictor_factory(
                settings,
                force_mock=False,
                project_root=root,
                assets_dir=root / "assets",
            )
            forced_mock = make_predictor_factory(
                AppSettings(model_path="missing.pt"),
                force_mock=True,
                project_root=root,
                assets_dir=root / "assets",
            )
            self.assertIsInstance(no_checkpoint(), MockPiecePredictor)
            self.assertIsInstance(forced_mock(), MockPiecePredictor)

    def test_explicit_missing_checkpoint_fails_instead_of_silently_mocking(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            factory = make_predictor_factory(
                AppSettings(model_path="missing.pt"),
                force_mock=False,
                project_root=root,
                assets_dir=root / "assets",
            )
            with self.assertRaises(FileNotFoundError):
                factory()

    def test_mock_capture_pairs_with_mock_predictor(self):
        checkpoint = PROJECT_ROOT / "models" / "best_cnn.pt"
        if not checkpoint.is_file():
            self.skipTest("the project checkpoint is not present")
        factory = make_predictor_factory(
            AppSettings(model_path=str(checkpoint), use_mock_capture=True),
            force_mock=False,
        )
        self.assertIsInstance(factory(), MockPiecePredictor)


if __name__ == "__main__":
    unittest.main()
