"""Fullscreen drag-to-select calibration window."""

from __future__ import annotations

import logging

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

from src.vision.geometry import find_monitor_for_screen, make_calibration

logger = logging.getLogger(__name__)


class CalibrationWindow(QWidget):
    accepted = Signal(object)
    cancelled = Signal()

    def __init__(
        self,
        screen,
        monitors: list[dict],
        orientation: str = "white",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            parent,
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint,
        )
        # A translucent full-screen window must not paint an opaque system
        # background. This is especially important on Linux/X11 and XWayland,
        # where a non-ARGB backing store shows up as a black screen.
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)
        self.setAutoFillBackground(False)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setScreen(screen)
        self.setGeometry(screen.geometry())

        self._screen = screen
        self._monitors = monitors
        self._orientation = (
            orientation if orientation in ("white", "black") else "white"
        )
        self._anchor: QPointF | None = None
        self._selection: QRectF | None = None
        self._accepted = False
        self._result_emitted = False
        self._error_message = ""

    def start(self) -> None:
        # Do not use showFullScreen() on Wayland. GNOME/mutter (>= 43.1)
        # draws an opaque black background behind *fullscreen* Wayland
        # toplevels, which turns this translucent calibration layer into a
        # black screen. A normal frameless window sized to the screen keeps
        # the ARGB transparency. X11 and Windows do not have that restriction,
        # so fullscreen there gives exact screen coverage.
        on_wayland = QGuiApplication.platformName().lower().startswith("wayland")
        self.setWindowState(Qt.WindowState.WindowNoState)
        self.setGeometry(self._screen.geometry())
        if on_wayland:
            self.show()
        else:
            self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        self.update()

    # --------------------------------------------------------------- painting
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Clear any stale/opaque backing-store content first; otherwise the
        # dim layer is composited on top of black on some Linux setups.
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        painter.setCompositionMode(
            QPainter.CompositionMode.CompositionMode_SourceOver
        )
        painter.fillRect(self.rect(), QColor(0, 0, 0, 140))

        if self._selection is not None and self._selection.width() > 0:
            # Cut a transparent hole so the board below stays fully visible.
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            painter.fillRect(self._selection, Qt.GlobalColor.transparent)
            painter.setCompositionMode(
                QPainter.CompositionMode.CompositionMode_SourceOver
            )

            self._draw_grid(painter, self._selection)
            painter.setPen(QPen(QColor("#22c55e"), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(self._selection)
            self._draw_size_label(painter, self._selection)

        self._draw_instructions(painter)

    def _draw_grid(self, painter: QPainter, rect: QRectF) -> None:
        painter.setPen(QPen(QColor(255, 255, 255, 95), 1))
        cell = rect.width() / 8.0
        for index in range(1, 8):
            x = rect.left() + index * cell
            painter.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
            y = rect.top() + index * cell
            painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))

    def _draw_size_label(self, painter: QPainter, rect: QRectF) -> None:
        text = f"{int(rect.width())} × {int(rect.height())} px"
        font = QFont(self.font())
        font.setPixelSize(12)
        painter.setFont(font)
        painter.setPen(QColor("#d7fbe8"))
        painter.drawText(
            QRectF(rect.left(), rect.bottom() + 6, rect.width(), 22),
            Qt.AlignmentFlag.AlignCenter,
            text,
        )

    def _draw_instructions(self, painter: QPainter) -> None:
        box = QRectF(self.width() / 2 - 280, 24, 560, 64)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(10, 12, 16, 210))
        painter.drawRoundedRect(box, 8, 8)

        font = QFont(self.font())
        font.setPixelSize(13)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("#f5f7fb"))
        painter.drawText(
            box.adjusted(12, 8, -12, -28),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            "Drag around the chess board",
        )

        font.setPixelSize(11)
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(QColor("#aab4c3"))
        painter.drawText(
            box.adjusted(12, 32, -12, -8),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            "Enter to confirm · Esc to cancel · F to flip · arrow keys to nudge",
        )

        orientation = (
            "White at bottom" if self._orientation == "white" else "Black at bottom"
        )
        font.setPixelSize(12)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("#9ec5ff"))
        painter.drawText(
            QRectF(self.width() / 2 - 150, self.height() - 48, 300, 24),
            Qt.AlignmentFlag.AlignCenter,
            f"Board view: {orientation}",
        )

        if self._error_message:
            error_box = QRectF(self.width() / 2 - 280, self.height() - 92, 560, 32)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(120, 30, 30, 230))
            painter.drawRoundedRect(error_box, 6, 6)
            painter.setPen(QColor("#fecaca"))
            painter.drawText(
                error_box.adjusted(10, 0, -10, 0),
                Qt.AlignmentFlag.AlignCenter,
                self._error_message,
            )

    # ---------------------------------------------------------------- mouse
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._anchor = event.position()
            self._selection = QRectF(self._anchor, self._anchor)
            self._error_message = ""
            self.update()
        elif event.button() == Qt.MouseButton.RightButton:
            self._anchor = None
            self._selection = None
            self.update()

    def mouseMoveEvent(self, event) -> None:
        if self._anchor is not None:
            self._selection = QRectF(self._anchor, event.position()).normalized()
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self._anchor is None:
            return
        rect = QRectF(self._anchor, event.position()).normalized()
        self._anchor = None
        self._selection = self._snap_square(rect)
        self.update()

    def _snap_square(self, rect: QRectF) -> QRectF | None:
        side = min(rect.width(), rect.height(), self.width(), self.height())
        if side < 32:
            return None
        x = min(max(0.0, rect.x()), max(0.0, self.width() - side))
        y = min(max(0.0, rect.y()), max(0.0, self.height() - side))
        return QRectF(x, y, side, side)

    # -------------------------------------------------------------- keyboard
    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self._cancel()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._accept()
            return
        if key == Qt.Key.Key_F:
            self._orientation = "black" if self._orientation == "white" else "white"
            self.update()
            return
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            self._nudge(
                key, 10 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
            )
            return
        super().keyPressEvent(event)

    def _nudge(self, key, amount: int) -> None:
        if self._selection is None:
            return
        dx = dy = 0
        if key == Qt.Key.Key_Left:
            dx = -amount
        elif key == Qt.Key.Key_Right:
            dx = amount
        elif key == Qt.Key.Key_Up:
            dy = -amount
        elif key == Qt.Key.Key_Down:
            dy = amount
        rect = self._selection.translated(dx, dy)
        rect.moveLeft(min(max(0.0, rect.left()), max(0.0, self.width() - rect.width())))
        rect.moveTop(min(max(0.0, rect.top()), max(0.0, self.height() - rect.height())))
        self._selection = rect
        self.update()

    def _accept(self) -> None:
        if self._selection is None or self._selection.width() < 32:
            self._draw_error("Drag a square around the board first.")
            return
        try:
            monitor = find_monitor_for_screen(
                self._screen.name(),
                self._screen.geometry().width(),
                self._screen.geometry().height(),
                self._screen.devicePixelRatio(),
                self._monitors,
            )
            # Use the actual top-left of this window. On Wayland the
            # compositor may place a normal frameless window itself, so the
            # screen origin is not guaranteed to be the window origin.
            origin = self.geometry().topLeft()
            calibration = make_calibration(
                (origin.x(), origin.y()),
                self._selection,
                self._screen.devicePixelRatio(),
                monitor,
                self._screen.name(),
                self._orientation,
            )
        except Exception as exc:
            logger.exception("Could not create calibration")
            self._draw_error(str(exc))
            return

        self._accepted = True
        self._result_emitted = True
        self.accepted.emit(calibration)
        self.close()

    def _cancel(self) -> None:
        if not self._result_emitted:
            self._result_emitted = True
            self.cancelled.emit()
        self.close()

    def _draw_error(self, message: str) -> None:
        logger.warning("Calibration error: %s", message)
        self._error_message = message
        self.setToolTip(message)
        self.update()

    def closeEvent(self, event) -> None:
        if not self._result_emitted:
            self._result_emitted = True
            self.cancelled.emit()
        super().closeEvent(event)
