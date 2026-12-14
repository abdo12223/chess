"""Persistent application settings and board calibration.

Both files live in ``config/`` and are JSON so they are easy to inspect and
easy to edit by hand. ``calibration.json`` is gitignored because it contains
coordinates that only make sense on one machine.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any

from src.config.settings import APP_SETTINGS_FILE, CALIBRATION_FILE, CONFIG_DIR

logger = logging.getLogger(__name__)


@dataclass
class BoardCalibration:
    """The board rectangle on screen, in both Qt logical and capture pixels."""

    logical_x: float
    logical_y: float
    logical_size: float
    physical_x: int
    physical_y: int
    physical_size: int
    screen_name: str = ""
    dpr: float = 1.0
    orientation: str = "white"  # "white" or "black" at the bottom
    inset: float = 0.0
    version: int = 1

    def __post_init__(self) -> None:
        if self.orientation not in ("white", "black"):
            raise ValueError(
                f"orientation must be 'white' or 'black', got {self.orientation!r}"
            )
        if self.logical_size <= 0 or self.physical_size <= 0:
            raise ValueError("board size must be positive")
        if self.dpr <= 0:
            raise ValueError("dpr must be positive")
        if self.inset < 0:
            raise ValueError("inset must not be negative")

    @property
    def physical_rect(self) -> tuple[int, int, int, int]:
        return (
            self.physical_x,
            self.physical_y,
            self.physical_size,
            self.physical_size,
        )

    @property
    def logical_rect(self) -> tuple[float, float, float, float]:
        return (self.logical_x, self.logical_y, self.logical_size, self.logical_size)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BoardCalibration:
        known = {f.name for f in fields(cls)}
        return cls(**{key: value for key, value in data.items() if key in known})


@dataclass
class AppSettings:
    capture_interval_ms: int = 2000
    confirmation_delay_ms: int = 400
    engine_path: str = ""
    model_path: str = ""
    engine_time_limit: float = 1.5
    engine_depth: int = 0  # 0 means use the time limit instead
    multipv: int = 3
    overlay_opacity: int = 170
    show_all_moves: bool = True
    always_on_top: bool = True
    auto_turn: bool = True
    side_to_move: str = "white"
    orientation: str = "white"
    use_mock_capture: bool = False

    def __post_init__(self) -> None:
        if self.side_to_move not in ("white", "black"):
            raise ValueError("side_to_move must be 'white' or 'black'")
        if self.orientation not in ("white", "black"):
            raise ValueError("orientation must be 'white' or 'black'")
        self.capture_interval_ms = max(250, int(self.capture_interval_ms))
        self.confirmation_delay_ms = max(50, int(self.confirmation_delay_ms))
        self.engine_time_limit = max(0.1, float(self.engine_time_limit))
        self.engine_depth = max(0, int(self.engine_depth))
        self.multipv = max(1, min(5, int(self.multipv)))
        self.overlay_opacity = max(20, min(255, int(self.overlay_opacity)))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AppSettings:
        known = {f.name for f in fields(cls)}
        return cls(**{key: value for key, value in data.items() if key in known})


class ConfigStore:
    """Load and save settings and calibration with safe defaults."""

    def __init__(self, config_dir: Path | None = None) -> None:
        self.config_dir = Path(config_dir) if config_dir is not None else CONFIG_DIR
        self.calibration_path = self.config_dir / CALIBRATION_FILE.name
        self.settings_path = self.config_dir / APP_SETTINGS_FILE.name

    def load_calibration(self) -> BoardCalibration | None:
        data = self._read_json(self.calibration_path)
        if not data:
            return None
        try:
            return BoardCalibration.from_dict(data)
        except (TypeError, ValueError) as exc:
            logger.warning("Ignoring invalid calibration file: %s", exc)
            return None

    def save_calibration(self, calibration: BoardCalibration) -> None:
        self._write_json(self.calibration_path, calibration.to_dict())

    def load_settings(self) -> AppSettings:
        data = self._read_json(self.settings_path)
        if not data:
            return AppSettings()
        try:
            return AppSettings.from_dict(data)
        except (TypeError, ValueError) as exc:
            logger.warning("Ignoring invalid settings file: %s", exc)
            return AppSettings()

    def save_settings(self, settings: AppSettings) -> None:
        self._write_json(self.settings_path, settings.to_dict())

    @staticmethod
    def _read_json(path: Path) -> dict[str, Any] | None:
        try:
            with path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, dict) else None
        except FileNotFoundError:
            return None
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Could not read %s: %s", path, exc)
            return None

    def _write_json(self, path: Path, data: dict[str, Any]) -> None:
        self.config_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(path.suffix + ".tmp")
        try:
            with tmp_path.open("w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2, sort_keys=True)
                handle.write("\n")
            tmp_path.replace(path)
        except OSError:
            logger.exception("Could not write %s", path)
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
