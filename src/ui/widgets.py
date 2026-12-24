"""Small reusable UI widgets used inside ControlPanel."""

from __future__ import annotations

from typing import ClassVar

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget

from src.core.types import MoveSuggestion

_RANK_COLORS = ("#22c55e", "#3b82f6", "#f59e0b")


def format_score(suggestion: MoveSuggestion | None) -> str:
    """Turn a Stockfish score (centipawns or mate) into short display text."""
    if suggestion is None:
        return "—"
    if suggestion.mate is not None:
        return f"M{suggestion.mate}" if suggestion.mate > 0 else f"-M{abs(suggestion.mate)}"
    if suggestion.score_cp is not None:
        return f"{suggestion.score_cp / 100.0:+.2f}"
    return "—"


class StatusDot(QWidget):
    """Colored circle showing the current app status (idle, watching, error...)."""

    COLORS: ClassVar[dict[str, str]] = {
        "idle": "#6b7280",
        "watching": "#22c55e",
        "analysing": "#3b82f6",
        "error": "#ef4444",
        "calibrating": "#f59e0b",
    }

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(10, 10)
        self._state = "idle"

    def set_state(self, state: str) -> None:
        self._state = state if state in self.COLORS else "idle"
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self.COLORS[self._state]))
        painter.drawEllipse(self.rect())


class MoveRow(QFrame):
    """One row in the 'Top moves' list: [rank badge] [move] ... [score] [depth]."""

    def __init__(self, rank: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("moveRow")
        self.setFixedHeight(36)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(8)

        self.rank_label = QLabel(str(rank), self)
        self.rank_label.setObjectName("rankBadge")
        self.rank_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.rank_label.setFixedSize(20, 20)
        self.rank_label.setStyleSheet(
            f"background: {_RANK_COLORS[rank - 1]}; color: #0b0d12; "
            "border-radius: 10px; font-weight: 700;"
        )

        self.move_label = QLabel("—", self)
        self.move_label.setObjectName("moveName")
        self.move_label.setMinimumWidth(58)

        self.score_label = QLabel("—", self)
        self.score_label.setObjectName("moveScore")
        self.score_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.detail_label = QLabel("", self)
        self.detail_label.setObjectName("muted")
        self.detail_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        layout.addWidget(self.rank_label)
        layout.addWidget(self.move_label)
        layout.addStretch(1)
        layout.addWidget(self.score_label)
        layout.addWidget(self.detail_label)

    def set_suggestion(self, suggestion: MoveSuggestion | None) -> None:
        if suggestion is None:
            self.move_label.setText("—")
            self.score_label.setText("—")
            self.detail_label.setText("")
            self.setToolTip("")
            return

        score_text = format_score(suggestion)
        self.move_label.setText(suggestion.san or suggestion.uci)
        self.score_label.setText(score_text)
        self.detail_label.setText(f"d{suggestion.depth}" if suggestion.depth else "")
        self.setToolTip(
            f"{suggestion.uci}\nscore: {score_text}\nPV: {' '.join(suggestion.pv[:8])}"
        )
