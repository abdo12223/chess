"""Datasets and DataLoaders for the chess-square classifier.

    from scripts.training.dataset import build_dataloaders
    train_loader, val_loader, test_loader = build_dataloaders()

Expected folders (the label of an image is the name of its folder):
    data/train/<class>/*.jpg    data/val/<class>/*.jpg    data/test/<class>/*.jpg

Quick check from the project root:  python -m scripts.training.dataset
"""
from collections.abc import Sequence
from pathlib import Path
from typing import Dict, Optional, Tuple, Union

from torch.utils.data import DataLoader, Sampler
from torchvision import datasets

from src.ml.labels import CLASS_NAMES
from src.ml.transforms import (
    DATASET_MEAN,
    DATASET_STD,
    IMG_SIZE,
    get_eval_transforms,
    get_train_transforms,
)

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
SPLITS = ("train", "val", "test")


def build_datasets(
    data_dir: Union[str, Path] = DATA_DIR,
    img_size: int = IMG_SIZE,
    mean: Sequence[float] = DATASET_MEAN,
    std: Sequence[float] = DATASET_STD,
    max_shift: int = 4,
) -> Dict[str, datasets.ImageFolder]:
    """One ``ImageFolder`` per split: augmentation for train, fixed preprocessing for val and test."""
    data_dir = Path(data_dir)
    transforms = {
        "train": get_train_transforms(
            img_size=img_size, mean=mean, std=std, max_shift=max_shift
        ),
        "val": get_eval_transforms(img_size=img_size, mean=mean, std=std),
        "test": get_eval_transforms(img_size=img_size, mean=mean, std=std),
    }
    image_datasets = {
        split: datasets.ImageFolder(data_dir / split, transform=transforms[split])
        for split in SPLITS
    }
    _check_classes(image_datasets)
    return image_datasets


def build_dataloaders(
    data_dir: Union[str, Path] = DATA_DIR,
    batch_size: int = 64,
    eval_batch_size: int = 256,
    num_workers: int = 0,
    train_sampler: Optional[Sampler] = None,
    img_size: int = IMG_SIZE,
    mean: Sequence[float] = DATASET_MEAN,
    std: Sequence[float] = DATASET_STD,
    max_shift: int = 4,
) -> Tuple[DataLoader, DataLoader, DataLoader]:
    """Build the train, validation and test DataLoaders.

    - train: shuffled and augmented. Pass ``train_sampler`` (for example a
      ``WeightedRandomSampler``) to replace the shuffling.
    - val / test: not shuffled, no augmentation, larger batches (no gradients are stored).
    - num_workers=0 on purpose: more workers can cause problems on Windows.
    """
    image_datasets = build_datasets(
        data_dir=data_dir,
        img_size=img_size,
        mean=mean,
        std=std,
        max_shift=max_shift,
    )
    train_loader = DataLoader(
        image_datasets["train"],
        batch_size=batch_size,
        shuffle=train_sampler is None,  # a sampler and shuffle=True cannot be combined
        sampler=train_sampler,
        num_workers=num_workers,
    )
    val_loader = DataLoader(image_datasets["val"], batch_size=eval_batch_size, num_workers=num_workers)
    test_loader = DataLoader(image_datasets["test"], batch_size=eval_batch_size, num_workers=num_workers)
    return train_loader, val_loader, test_loader


def _check_classes(image_datasets: Dict[str, datasets.ImageFolder]) -> None:
    """Stop early if a split has different class folders than ``CLASS_NAMES``.

    ``ImageFolder`` numbers the classes it finds. If one split misses a folder
    (or has an extra one), the numbers shift silently and every score is wrong.
    """
    expected = list(CLASS_NAMES)
    for split, dataset in image_datasets.items():
        if dataset.classes != expected:
            missing = sorted(set(expected) - set(dataset.classes))
            extra = sorted(set(dataset.classes) - set(expected))
            raise ValueError(
                f"Class folders of '{split}' do not match CLASS_NAMES (missing: {missing}, unexpected: {extra})"
            )


if __name__ == "__main__":
    loaders = dict(zip(SPLITS, build_dataloaders()))
    for split, loader in loaders.items():
        images, labels = next(iter(loader))
        print(f"{split:5s}: {len(loader.dataset):5d} images, {len(loader):3d} batches, batch {tuple(images.shape)}")
    print("classes:", loaders["train"].dataset.classes)
