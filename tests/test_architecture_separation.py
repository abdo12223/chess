"""Tests enforcing clean Frontend / Backend separation and score formatting."""

from __future__ import annotations

import ast
from pathlib import Path

from src.config.settings import PROJECT_ROOT
from src.core.types import MoveSuggestion
from src.ui.widgets import format_score


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module)
    return imports


def test_backend_has_no_ui_or_widget_imports() -> None:
    backend_path = PROJECT_ROOT / "src" / "core" / "backend.py"
    imports = _imported_modules(backend_path)
    forbidden = ("PySide6.QtWidgets", "PySide6.QtGui", "src.ui")
    violations = [
        mod
        for mod in sorted(imports)
        if any(mod == prefix or mod.startswith(prefix + ".") for prefix in forbidden)
    ]
    assert not violations, f"Backend must stay UI-free; found imports: {violations}"


def test_frontend_has_no_ml_engine_or_worker_imports() -> None:
    ui_dir = PROJECT_ROOT / "src" / "ui"
    forbidden = (
        "torch",
        "torchvision",
        "chess.engine",
        "src.ml",
        "src.chess_logic",
        "src.core.worker",
        "src.core.backend",
        "src.core.pipeline",
    )
    violations: list[str] = []
    for py_file in sorted(ui_dir.glob("*.py")):
        for mod in sorted(_imported_modules(py_file)):
            if any(mod == prefix or mod.startswith(prefix + ".") for prefix in forbidden):
                violations.append(f"{py_file.name} -> {mod}")
    assert not violations, f"Frontend must stay decoupled from backend logic: {violations}"


def test_format_score_handles_centipawns_and_mate() -> None:
    assert format_score(None) == "—"
    assert format_score(MoveSuggestion(1, "e2e4", "e4", score_cp=125)) == "+1.25"
    assert format_score(MoveSuggestion(1, "e2e4", "e4", score_cp=-40)) == "-0.40"
    assert format_score(MoveSuggestion(1, "e2e4", "e4", mate=3)) == "M3"
    assert format_score(MoveSuggestion(1, "e2e4", "e4", mate=-2)) == "-M2"
