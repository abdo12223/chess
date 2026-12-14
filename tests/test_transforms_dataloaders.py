"""Tests for the image transforms and the DataLoaders.

Run from the project root:
    python -m unittest tests.test_transforms_dataloaders -v
"""
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from src.ml.labels import CLASS_NAMES, NUM_CLASSES
from src.ml.transforms import (
    IMAGENET_MEAN,
    IMAGENET_STD,
    IMG_SIZE,
    denormalize,
    get_eval_transforms,
    get_train_transforms,
    preprocess_squares,
)
from scripts.training.dataset import DATA_DIR, SPLITS, build_dataloaders, build_datasets


def random_rgb(height=64, width=64, seed=0):
    """A random uint8 RGB image as a writable (H, W, 3) array."""
    rng = np.random.default_rng(seed)
    return rng.integers(0, 256, size=(height, width, 3), dtype=np.uint8)


def make_fake_dataset(root, images_per_class=3):
    """data/<split>/<class>/*.png with one flat color per class, enough to test the loaders."""
    for split in SPLITS:
        for index, name in enumerate(CLASS_NAMES):
            folder = Path(root) / split / name
            folder.mkdir(parents=True)
            for number in range(images_per_class):
                color = (index * 18 % 256, 40, number * 60)
                Image.new("RGB", (64, 64), color).save(folder / f"{number:04d}.png")


class TestTransforms(unittest.TestCase):

    def test_eval_output_shape_and_type(self):
        image = Image.fromarray(random_rgb(100, 80))  # not 64x64 on purpose
        tensor = get_eval_transforms()(image)
        self.assertEqual(tuple(tensor.shape), (3, IMG_SIZE, IMG_SIZE))
        self.assertEqual(tensor.dtype, torch.float32)
        self.assertTrue(torch.isfinite(tensor).all())

    def test_eval_is_deterministic(self):
        image = Image.fromarray(random_rgb())
        transform = get_eval_transforms()
        self.assertTrue(torch.equal(transform(image), transform(image)))

    def test_train_keeps_shape_but_is_random(self):
        image = Image.fromarray(random_rgb())
        transform = get_train_transforms()
        torch.manual_seed(0)
        first, second = transform(image), transform(image)
        self.assertEqual(tuple(first.shape), (3, IMG_SIZE, IMG_SIZE))
        self.assertFalse(torch.equal(first, second))

    def test_denormalize_undoes_normalize(self):
        array = random_rgb()
        tensor = get_eval_transforms()(Image.fromarray(array))
        restored = denormalize(tensor).permute(1, 2, 0).numpy()
        self.assertTrue(np.allclose(restored, array / 255, atol=1e-5))


class TestPreprocessSquares(unittest.TestCase):

    def test_bgr_square_gets_same_tensor_as_training_pipeline(self):
        # The most important check: the app must feed the model what training fed it.
        rgb = random_rgb()
        bgr = np.ascontiguousarray(rgb[:, :, ::-1])  # what OpenCV would give us
        expected = get_eval_transforms()(Image.fromarray(rgb))
        got = preprocess_squares([bgr])[0]
        self.assertTrue(torch.allclose(got, expected, atol=1e-6))

    def test_batch_shape_and_any_square_size(self):
        squares = [random_rgb(90, 90, seed=1), random_rgb(64, 64, seed=2), random_rgb(120, 100, seed=3)]
        batch = preprocess_squares(squares)
        self.assertEqual(tuple(batch.shape), (3, 3, IMG_SIZE, IMG_SIZE))

    def test_bad_input_is_rejected(self):
        with self.assertRaises(ValueError):
            preprocess_squares([])
        with self.assertRaises(ValueError):  # 4 channels, e.g. BGRA straight from mss
            preprocess_squares([np.zeros((64, 64, 4), dtype=np.uint8)])
        with self.assertRaises(ValueError):  # float image would not be scaled correctly
            preprocess_squares([np.zeros((64, 64, 3), dtype=np.float32)])


class TestLabels(unittest.TestCase):

    def test_class_names(self):
        self.assertEqual(NUM_CLASSES, 13)
        self.assertEqual(list(CLASS_NAMES), sorted(CLASS_NAMES))  # ImageFolder sorts folder names

    def test_labels_match_board_state_builder(self):
        # The labels the model predicts must be the ones BoardStateBuilder understands.
        try:
            from src.chess_logic.board_state_builder import BoardStateBuilder
        except ImportError:
            self.skipTest("python-chess is not installed")
        known = set(BoardStateBuilder().piece_mapping) | {"empty"}
        self.assertEqual(set(CLASS_NAMES), known)


class TestDataLoaders(unittest.TestCase):

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        make_fake_dataset(self.root)

    def test_loaders_give_correct_batches(self):
        train_loader, val_loader, test_loader = build_dataloaders(self.root, batch_size=8)
        images, labels = next(iter(train_loader))
        self.assertEqual(tuple(images.shape), (8, 3, IMG_SIZE, IMG_SIZE))
        self.assertEqual(labels.dtype, torch.int64)
        self.assertTrue(((labels >= 0) & (labels < NUM_CLASSES)).all())
        self.assertEqual(len(val_loader.dataset), NUM_CLASSES * 3)
        self.assertEqual(len(test_loader.dataset), NUM_CLASSES * 3)

    def test_val_and_test_are_fixed(self):
        _, val_loader, _ = build_dataloaders(self.root)
        first = next(iter(val_loader))
        second = next(iter(val_loader))
        self.assertTrue(torch.equal(first[0], second[0]))
        self.assertTrue(torch.equal(first[1], second[1]))

    def test_missing_class_folder_is_detected(self):
        shutil.rmtree(self.root / "val" / "w_K")
        with self.assertRaises(ValueError) as caught:
            build_datasets(self.root)
        self.assertIn("val", str(caught.exception))
        self.assertIn("w_K", str(caught.exception))

    def test_extra_class_folder_is_detected(self):
        (self.root / "test" / "b_x").mkdir()
        Image.new("RGB", (64, 64)).save(self.root / "test" / "b_x" / "0000.png")
        with self.assertRaises(ValueError):
            build_datasets(self.root)

    def test_custom_sampler_replaces_shuffling(self):
        sampler = torch.utils.data.SequentialSampler(build_datasets(self.root)["train"])
        train_loader, _, _ = build_dataloaders(self.root, batch_size=4, train_sampler=sampler)
        labels = torch.cat([batch_labels for _, batch_labels in train_loader])
        self.assertEqual(labels.tolist(), sorted(labels.tolist()))  # sequential = folder order

    def test_custom_size_stats_and_max_shift_propagate(self):
        datasets_map = build_datasets(
            self.root,
            img_size=128,
            mean=IMAGENET_MEAN,
            std=IMAGENET_STD,
            max_shift=8,
        )
        sample_path, _ = datasets_map["val"].samples[0]
        with Image.open(sample_path) as img:
            expected_eval = get_eval_transforms(
                128, IMAGENET_MEAN, IMAGENET_STD
            )(img.convert("RGB"))

        val_tensor, _ = datasets_map["val"][0]
        test_tensor, _ = datasets_map["test"][0]
        self.assertTrue(torch.allclose(val_tensor, expected_eval, atol=1e-6))
        self.assertTrue(torch.allclose(test_tensor, expected_eval, atol=1e-6))

        train_tf = datasets_map["train"].transform
        crop_step = next(t for t in train_tf.transforms if hasattr(t, "padding"))
        norm_step = next(t for t in train_tf.transforms if hasattr(t, "mean"))
        self.assertEqual(crop_step.size, (128, 128))
        self.assertEqual(tuple(crop_step.padding), (8, 8, 8, 8))
        self.assertEqual(tuple(norm_step.mean), IMAGENET_MEAN)
        self.assertEqual(tuple(norm_step.std), IMAGENET_STD)


@unittest.skipUnless((DATA_DIR / "train").is_dir(), "the real dataset is not in data/")
class TestRealDataset(unittest.TestCase):

    def test_real_data_loads(self):
        # Sizes are not hard-coded: they change whenever the data team cleans the dataset.
        for split, dataset in build_datasets().items():
            self.assertEqual(dataset.classes, list(CLASS_NAMES), split)
            self.assertGreater(len(dataset), 0, split)
        train_loader, _, _ = build_dataloaders(batch_size=16)
        images, _labels = next(iter(train_loader))
        self.assertEqual(tuple(images.shape), (16, 3, IMG_SIZE, IMG_SIZE))
        self.assertTrue(torch.isfinite(images).all())


if __name__ == "__main__":
    unittest.main()
