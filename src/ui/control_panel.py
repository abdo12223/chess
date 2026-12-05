"""Compact control panel for the chess assistant."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from src.core.types import AnalysisResult, MoveSuggestion
from src.ui.widgets import MoveRow, StatusDot


class ControlPanel(QWidget):
    calibrate_requested = Signal()
    start_requested = Signal()
    stop_requested = Signal()
    analyse_now_requested = Signal()
    side_changed = Signal(str)
    orientation_changed = Signal(str)
    opacity_changed = Signal(int)
    show_all_changed = Signal(bool)
    always_on_top_changed = Signal(bool)
    mock_changed = Signal(bool)
    closing = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("controlPanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setWindowTitle("Chess Assistant")
        self.setMinimumWidth(340)
        self.setMaximumWidth(440)
        self.resize(370, 660)
        self._started = False
        self._always_on_top = True

        self._build_ui()
        self._connect_signals()
        self._install_shortcuts()

    # ------------------------------------------------------------------- UI
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel("Chess Assistant", self)
        title.setObjectName("title")
        self.status_dot = StatusDot(self)
        self.status_label = QLabel("Idle", self)
        self.status_label.setObjectName("status")
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self.status_dot)
        header.addWidget(self.status_label)
        root.addLayout(header)

        self.detail_label = QLabel("Calibrate the board to begin.", self)
        self.detail_label.setObjectName("muted")
        self.detail_label.setWordWrap(True)
        root.addWidget(self.detail_label)

        buttons = QHBoxLayout()
        self.calibrate_button = QPushButton("Calibrate board", self)
        self.start_button = QPushButton("Start", self)
        self.start_button.setObjectName("primary")
        self.analyse_button = QPushButton("Analyse now", self)
        self.analyse_button.setEnabled(False)
        buttons.addWidget(self.calibrate_button, 1)
        buttons.addWidget(self.start_button, 1)
        buttons.addWidget(self.analyse_button, 1)
        root.addLayout(buttons)

        root.addWidget(self._build_fen_group())
        root.addWidget(self._build_suggestions_group())
        root.addWidget(self._build_settings_group())

        footer = QVBoxLayout()
        footer.setSpacing(2)
        self.timings_label = QLabel("capture — · model — · engine —", self)
        self.timings_label.setObjectName("muted")
        footer.addWidget(self.timings_label)

        backend_row = QHBoxLayout()
        self.model_label = QLabel("Model: mock", self)
        self.model_label.setObjectName("muted")
        self.engine_label = QLabel("Engine: mock", self)
        self.engine_label.setObjectName("muted")
        backend_row.addWidget(self.model_label)
        backend_row.addStretch(1)
        backend_row.addWidget(self.engine_label)
        footer.addLayout(backend_row)
        root.addLayout(footer)

    def _build_fen_group(self) -> QGroupBox:
        group = QGroupBox("Detected position", self)
        layout = QVBoxLayout(group)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(5)

        row = QHBoxLayout()
        self.fen_edit = QLineEdit(self)
        self.fen_edit.setReadOnly(True)
        self.fen_edit.setPlaceholderText("No position detected yet")
        self.copy_button = QPushButton("Copy", self)
        self.copy_button.setFixedWidth(56)
        row.addWidget(self.fen_edit, 1)
        row.addWidget(self.copy_button)
        layout.addLayout(row)

        confidence_row = QHBoxLayout()
        confidence_label = QLabel("Confidence", self)
        confidence_label.setObjectName("muted")
        self.confidence_bar = QProgressBar(self)
        self.confidence_bar.setRange(0, 100)
        self.confidence_bar.setValue(0)
        self.confidence_bar.setTextVisible(False)
        self.confidence_bar.setFixedHeight(6)
        self.confidence_value = QLabel("—", self)
        self.confidence_value.setObjectName("muted")
        self.confidence_value.setFixedWidth(38)
        self.confidence_value.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        confidence_row.addWidget(confidence_label)
        confidence_row.addWidget(self.confidence_bar, 1)
        confidence_row.addWidget(self.confidence_value)
        layout.addLayout(confidence_row)
        return group

    def _build_suggestions_group(self) -> QGroupBox:
        group = QGroupBox("Top moves", self)
        layout = QVBoxLayout(group)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(4)
        self.move_rows = [MoveRow(index + 1, self) for index in range(3)]
        for row in self.move_rows:
            layout.addWidget(row)
        return group

    def _build_settings_group(self) -> QGroupBox:
        group = QGroupBox("Settings", self)
        layout = QGridLayout(group)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setHorizontalSpacing(8)
        layout.setVerticalSpacing(6)

        layout.addWidget(QLabel("Side to move", self), 0, 0)
        self.side_combo = QComboBox(self)
        self.side_combo.addItem("White", "white")
        self.side_combo.addItem("Black", "black")
        layout.addWidget(self.side_combo, 0, 1)

        layout.addWidget(QLabel("Board view", self), 1, 0)
        self.orientation_combo = QComboBox(self)
        self.orientation_combo.addItem("White at bottom", "white")
        self.orientation_combo.addItem("Black at bottom", "black")
        layout.addWidget(self.orientation_combo, 1, 1)

        layout.addWidget(QLabel("Overlay opacity", self), 2, 0)
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal, self)
        self.opacity_slider.setRange(40, 255)
        self.opacity_slider.setValue(170)
        layout.addWidget(self.opacity_slider, 2, 1)

        self.show_all_check = QCheckBox("Show all 3 moves", self)
        self.show_all_check.setChecked(True)
        layout.addWidget(self.show_all_check, 3, 0, 1, 2)

        self.always_on_top_check = QCheckBox("Always on top", self)
        self.always_on_top_check.setChecked(True)
        layout.addWidget(self.always_on_top_check, 4, 0, 1, 2)

        self.mock_check = QCheckBox("Demo mode (mock capture)", self)
        self.mock_check.setToolTip(
            "Uses a synthetic board and the mock model. Required on Wayland "
            "until a native capture backend is added."
        )
        layout.addWidget(self.mock_check, 5, 0, 1, 2)
        return group

    def _connect_signals(self) -> None:
        self.calibrate_button.clicked.connect(self.calibrate_requested)
        self.start_button.clicked.connect(self._on_start_clicked)
        self.analyse_button.clicked.connect(self.analyse_now_requested)
        self.copy_button.clicked.connect(self._copy_fen)
        self.side_combo.currentIndexChanged.connect(
            lambda: self.side_changed.emit(str(self.side_combo.currentData()))
        )
        self.orientation_combo.currentIndexChanged.connect(
            lambda: self.orientation_changed.emit(
                str(self.orientation_combo.currentData())
            )
        )
        self.opacity_slider.valueChanged.connect(self.opacity_changed)
        self.show_all_check.toggled.connect(self.show_all_changed)
        self.always_on_top_check.toggled.connect(self._on_always_on_top)
        self.mock_check.toggled.connect(self.mock_changed)

    def _install_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+R"), self).activated.connect(
            self.calibrate_requested
        )
        QShortcut(QKeySequence("Ctrl+Space"), self).activated.connect(
            self._on_start_clicked
        )

    def _on_start_clicked(self) -> None:
        if self._started:
            self.stop_requested.emit()
        else:
            self.start_requested.emit()

    def _on_always_on_top(self, enabled: bool) -> None:
        self._always_on_top = bool(enabled)
        self._apply_always_on_top(self._always_on_top)
        self.always_on_top_changed.emit(self._always_on_top)

    def _copy_fen(self) -> None:
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText(self.fen_edit.text())

    # --------------------------------------------------------------- public API
    def set_state(self, state: str, message: str = "") -> None:
        self.status_dot.set_state(state)
        labels = {
            "idle": "Idle",
            "watching": "Watching",
            "analysing": "Analysing",
            "error": "Error",
            "calibrating": "Calibrating",
        }
        self.status_label.setText(labels.get(state, state.title()))
        if message:
            self.detail_label.setText(message)

    def set_started(self, started: bool) -> None:
        self._started = bool(started)
        self.start_button.setText("Stop" if self._started else "Start")
        self.start_button.setObjectName("danger" if self._started else "primary")
        self.start_button.style().unpolish(self.start_button)
        self.start_button.style().polish(self.start_button)

    def set_calibrated(self, calibrated: bool) -> None:
        self.start_button.setEnabled(bool(calibrated))
        self.analyse_button.setEnabled(bool(calibrated))

    def set_fen(self, fen: str) -> None:
        self.fen_edit.setText(fen or "")

    def set_confidence(self, value: float) -> None:
        percent = max(0, min(100, round(value * 100)))
        self.confidence_bar.setValue(percent)
        self.confidence_value.setText(f"{percent}%")

    def set_suggestions(self, suggestions: list[MoveSuggestion]) -> None:
        for index, row in enumerate(self.move_rows):
            row.set_suggestion(suggestions[index] if index < len(suggestions) else None)

    def set_analysis(self, result: AnalysisResult) -> None:
        self.set_suggestions(result.suggestions)
        self.set_confidence(result.confidence)
        self.set_fen(result.fen)
        self.set_timings(result)

    def set_timings(self, result: AnalysisResult) -> None:
        self.timings_label.setText(
            f"capture {result.capture_ms} ms · model {result.predict_ms} ms · "
            f"engine {result.engine_ms} ms"
        )

    def set_engine_label(self, text: str) -> None:
        self.engine_label.setText(text)

    def set_model_label(self, text: str) -> None:
        self.model_label.setText(text)

    def set_side(self, side: str) -> None:
        index = self.side_combo.findData(side)
        if index >= 0:
            self.side_combo.blockSignals(True)
            self.side_combo.setCurrentIndex(index)
            self.side_combo.blockSignals(False)

    def set_orientation(self, orientation: str) -> None:
        index = self.orientation_combo.findData(orientation)
        if index >= 0:
            self.orientation_combo.blockSignals(True)
            self.orientation_combo.setCurrentIndex(index)
            self.orientation_combo.blockSignals(False)

    def set_opacity(self, value: int) -> None:
        self.opacity_slider.blockSignals(True)
        self.opacity_slider.setValue(value)
        self.opacity_slider.blockSignals(False)

    def set_show_all(self, enabled: bool) -> None:
        self.show_all_check.blockSignals(True)
        self.show_all_check.setChecked(bool(enabled))
        self.show_all_check.blockSignals(False)

    def set_mock_mode(self, enabled: bool) -> None:
        self.mock_check.blockSignals(True)
        self.mock_check.setChecked(bool(enabled))
        self.mock_check.blockSignals(False)

    def set_always_on_top(self, enabled: bool) -> None:
        enabled = bool(enabled)
        self._always_on_top = enabled
        self.always_on_top_check.blockSignals(True)
        self.always_on_top_check.setChecked(enabled)
        self.always_on_top_check.blockSignals(False)
        self._apply_always_on_top(enabled)

    def _apply_always_on_top(self, enabled: bool) -> None:
        current = bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        if current == enabled:
            return
        geometry = self.geometry()
        was_visible = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, enabled)
        self.setGeometry(geometry)
        if was_visible:
            self.show()

    def set_mock_available(self, available: bool, reason: str = "") -> None:
        self.mock_check.setEnabled(available)
        if reason:
            self.mock_check.setToolTip(reason)

    def closeEvent(self, event) -> None:
        self.closing.emit()
        super().closeEvent(event)
