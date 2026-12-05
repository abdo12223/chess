from pathlib import Path

# Project root directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Datasets directories
DATASETS_DIR = PROJECT_ROOT / "data"
TRAIN_DATA_DIR = DATASETS_DIR / "train"
TEST_DATA_DIR = DATASETS_DIR / "test"
VALIDATION_DATA_DIR = DATASETS_DIR / "validation"

# Assets and models directories
ASSETS_DIR = PROJECT_ROOT / "assets"
ENGINE_DIR = PROJECT_ROOT / "engines"
MODELS_DIR = PROJECT_ROOT / "models"

