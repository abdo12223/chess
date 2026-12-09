"""Model definitions shared by training and inference."""

from torch import nn
from torchvision.models import ResNet18_Weights, resnet18

from src.ml.labels import NUM_CLASSES


def build_chess_resnet18(
    num_classes: int = NUM_CLASSES,
    *,
    pretrained: bool = False,
    dropout: float = 0.3,
) -> nn.Module:
    """Build the ResNet-18 head used by the training notebook and the app."""
    if num_classes <= 0:
        raise ValueError("num_classes must be positive")
    if not 0.0 <= dropout < 1.0:
        raise ValueError("dropout must be in [0, 1)")

    weights = ResNet18_Weights.DEFAULT if pretrained else None
    model = resnet18(weights=weights)
    model.fc = nn.Sequential(
        nn.Dropout(p=dropout),
        nn.Linear(model.fc.in_features, num_classes),
    )
    return model
