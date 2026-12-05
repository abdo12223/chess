"""Image preprocessing shared by training and live inference.

The model must receive the same kind of tensor while it trains and while the
app runs, so both pipelines live here, in one place:

* ``get_train_transforms()`` - training split: preprocessing + light augmentation
* ``get_eval_transforms()``  - validation, test and the running app
* ``preprocess_squares()``   - app entry point: OpenCV squares -> model batch

Built with ``torchvision.transforms.v2`` (Week 8):
    ToImage -> Resize -> [augmentation, train only] -> ToDtype -> Normalize
"""
from typing import Optional, Sequence

import numpy as np
import torch
from torchvision.transforms import v2

IMG_SIZE = 64  # dataset images are 64x64; squares cut from the screen are resized to this

# Per-channel (R, G, B) statistics of the TRAINING images only, measured in
# Notebook/EDA.ipynb (section 6.3) and re-checked in Notebook/transforms_dataloaders.ipynb.
DATASET_MEAN = (0.6146, 0.5712, 0.5262)
DATASET_STD = (0.2717, 0.2655, 0.2731)

# Use these instead (in training AND in the app) only if the team fine-tunes a
# backbone that was pretrained on ImageNet.
IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)


def get_eval_transforms(
    img_size: int = IMG_SIZE,
    mean: Sequence[float] = DATASET_MEAN,
    std: Sequence[float] = DATASET_STD,
) -> v2.Compose:
    """Fixed preprocessing for validation, test and the running app.

    Accepts a PIL image or an RGB uint8 NumPy array of any size.
    Returns a float tensor of shape (3, img_size, img_size).
    """
    return v2.Compose([
        v2.ToImage(),
        v2.Resize((img_size, img_size), antialias=True),
        v2.ToDtype(torch.float32, scale=True),
        v2.Normalize(mean=mean, std=std),
    ])


def get_train_transforms(
    img_size: int = IMG_SIZE,
    mean: Sequence[float] = DATASET_MEAN,
    std: Sequence[float] = DATASET_STD,
    max_shift: int = 4,
) -> v2.Compose:
    """Same preprocessing as the eval pipeline, plus light random augmentation.

    Each augmentation imitates something that really changes between screen
    captures, and none of them can change which piece is in the square:

    * RandomCrop with reflect padding: the square moves by up to ``max_shift``
      pixels (the board region is drawn by hand, so squares are never cut exactly).
      Reflect padding avoids the black borders a plain shift would create.
    * ColorJitter: small brightness / contrast / saturation changes (screens differ).
      Hue is left alone: the data already has many board and piece colors, and what
      separates ``b_`` from ``w_`` is mostly how dark or light the piece looks.
    * GaussianBlur on 1 image out of 5: other screen or board sizes look softer.

    No flips (a capture never mirrors the board) and no rotation (the board on
    screen is axis-aligned).
    """
    return v2.Compose([
        v2.ToImage(),
        v2.Resize((img_size, img_size), antialias=True),
        v2.RandomCrop(img_size, padding=max_shift, padding_mode="reflect"),
        v2.ColorJitter(brightness=0.2, contrast=0.2, saturation=0.1),
        v2.RandomApply([v2.GaussianBlur(kernel_size=3, sigma=(0.1, 1.0))], p=0.2),
        v2.ToDtype(torch.float32, scale=True),
        v2.Normalize(mean=mean, std=std),
    ])


def preprocess_squares(
    squares_bgr: Sequence[np.ndarray],
    transform: Optional[v2.Compose] = None,
) -> torch.Tensor:
    """Turn board squares cut with OpenCV into a batch the model can read.

    OpenCV (``ScreenCapture``, ``BoardDetector.crop_board``) gives BGR arrays,
    while the model was trained on RGB images, so the channels are reversed here.
    Squares may have any size; they are resized to ``IMG_SIZE``.

    Args:
        squares_bgr: list of (H, W, 3) uint8 BGR arrays, e.g. the 64 squares of a board.
        transform: preprocessing to use; defaults to ``get_eval_transforms()``.

    Returns:
        Float tensor of shape (N, 3, IMG_SIZE, IMG_SIZE).
    """
    if len(squares_bgr) == 0:
        raise ValueError("preprocess_squares needs at least one square")
    if transform is None:
        transform = get_eval_transforms()
    
    tensors = []
    for square in squares_bgr:
        square = np.asarray(square)
        if square.ndim != 3 or square.shape[2] != 3 or square.dtype != np.uint8:
            raise ValueError(
                f"expected a (H, W, 3) uint8 BGR array, got shape {square.shape} and dtype {square.dtype}"
            )
        rgb = np.ascontiguousarray(square[:, :, ::-1])  # BGR -> RGB
        tensors.append(transform(rgb))
    return torch.stack(tensors)


def denormalize(
    images: torch.Tensor,
    mean: Sequence[float] = DATASET_MEAN,
    std: Sequence[float] = DATASET_STD,
) -> torch.Tensor:
    """Undo ``Normalize`` so images can be shown with ``plt.imshow``.

    Accepts (3, H, W) or (N, 3, H, W); values come back in [0, 1].
    """
    mean = torch.tensor(mean).view(3, 1, 1)
    std = torch.tensor(std).view(3, 1, 1)
    return (images * std + mean).clamp(0, 1)
