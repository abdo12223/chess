from pathlib import Path

# Project root directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Dataset directories
DATASETS_DIR = PROJECT_ROOT / "data"
TRAIN_DATA_DIR = DATASETS_DIR / "train"
TEST_DATA_DIR = DATASETS_DIR / "test"
VALIDATION_DATA_DIR = DATASETS_DIR / "val"

# Assets and models directories
ASSETS_DIR = PROJECT_ROOT / "assets"
ENGINE_DIR = ASSETS_DIR / "engines"
MODELS_DIR = ASSETS_DIR / "models"

# Configuration and logs
CONFIG_DIR = PROJECT_ROOT / "config"
CALIBRATION_FILE = CONFIG_DIR / "calibration.json"
APP_SETTINGS_FILE = CONFIG_DIR / "app_settings.json"
LOG_DIR = PROJECT_ROOT / "logs"
