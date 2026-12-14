"""Transparent, click-through overlay that draws the engine suggestions."""

from __future__ import annotations

import logging
import math

import chess
from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, Slot
from PySide6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QPainter,
    QPen,
    QPolygonF,
)
from PySide6.QtWidgets import QWidget

from src.core.types import AnalysisResult, MoveSuggestion
from src.utils.platform.overlay import NoopOverlayBackend
from src.vision.geometry import BoardGeometry

logger = logging.getLogger(__name__)

_COLORS = ("#22c55e", "#3b82f6", "#f59e0b")


class OverlayWindow(QWidget):
    def __init__(self, platform_backend=None, parent: QWidget | None = None) -> None:
        super().__init__(
            parent,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.X11BypassWindowManagerHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAutoFillBackground(False)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setWindowTitle("Chess Assistant Overlay")

        self._platform = platform_backend or NoopOverlayBackend()
        self._geometry: BoardGeometry | None = None
        self._suggestions: list[MoveSuggestion] = []
        self._opacity = 170
        self._show_all = True
        self._test_mode = False
        self._was_visible_for_capture = False
        self._capture_restore_allowed = True

    # ------------------------------------------------------------------ setup
    def set_board_geometry(self, geometry: BoardGeometry) -> None:
        self._geometry = geometry
        rect = geometry.logical_rect

        screen = QGuiApplication.screenAt(rect.center().toPoint())
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        if screen is not None:
            self.setGeometry(screen.geometry())
        else:
            self.setGeometry(
                round(rect.x()),
                round(rect.y()),
                max(1, round(rect.width())),
                max(1, round(rect.height())),
            )
        logger.info(
            "Overlay geometry set: window=%s board=%s dpr=%s",
            self.geometry(),
            rect,
            self.devicePixelRatioF(),
        )
        self.update()

    def _window_origin(self) -> QPointF:
        return QPointF(self.mapToGlobal(QPoint(0, 0)))

    def _board_offset(self) -> QPointF:
        if self._geometry is None:
            return QPointF()
        return self._geometry.logical_rect.topLeft() - self._window_origin()

    def _board_rect(self) -> QRectF:
        assert self._geometry is not None
        return QRectF(self._board_offset(), self._geometry.logical_rect.size())

    def _square_rect(self, square: int) -> QRectF:
        assert self._geometry is not None
        return self._geometry.square_rect(square).translated(self._board_offset())

    def set_suggestions(self, suggestions: list[MoveSuggestion]) -> None:
        self._suggestions = list(suggestions or [])
        self.update()

    def set_result(self, result: AnalysisResult) -> None:
        self.set_suggestions(result.suggestions)

    def clear(self) -> None:
        self._suggestions = []
        self._test_mode = False
        self.update()

    def set_opacity(self, value: int) -> None:
        self._opacity = max(20, min(255, int(value)))
        self.update()

    def set_show_all(self, enabled: bool) -> None:
        self._show_all = bool(enabled)
        self.update()

    def set_test_mode(self, enabled: bool) -> None:
        self._test_mode = bool(enabled)
        self.update()

    # --------------------------------------------------------------- Qt events
    def showEvent(self, event) -> None:
        super().showEvent(event)
        logger.info(
            "Overlay SHOW geo=%s platform=%s",
            self.geometry(),
            QGuiApplication.platformName(),
        )
        try:
            self._platform.apply(self)
            self._platform.exclude_from_capture(self)
        except Exception:
            logger.exception("Could not apply overlay platform settings")
        self.raise_()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        logger.info(
            "Overlay HIDE (was_visible_for_capture=%s, restore_allowed=%s)",
            self._was_visible_for_capture,
            self._capture_restore_allowed,
        )

    @Slot()
    def hide_for_capture(self) -> None:
        if not self._capture_restore_allowed:
            logger.info("hide_for_capture ignored (restore not allowed)")
            return
        if self.isVisible():
            logger.info("hide_for_capture: hiding overlay")
            self._was_visible_for_capture = True
            self.hide()

    @Slot()
    def show_after_capture(self) -> None:
        if not self._capture_restore_allowed:
            logger.info("show_after_capture ignored (restore not allowed)")
            self._was_visible_for_capture = False
            return
        if self._was_visible_for_capture:
            logger.info("show_after_capture: restoring overlay")
            self._was_visible_for_capture = False
            self.show()
            self.raise_()
        else:
            logger.info("show_after_capture: nothing to restore")

    def set_capture_restore_allowed(self, allowed: bool) -> None:
        self._capture_restore_allowed = bool(allowed)
        if not allowed:
            self._was_visible_for_capture = False

    def cancel_capture_restore(self) -> None:
        self._was_visible_for_capture = False

    # ---------------------------------------------------------------- painting
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        painter.setCompositionMode(
            QPainter.CompositionMode.CompositionMode_SourceOver
        )

        if self._geometry is None:
            return

        if self._test_mode:
            self._paint_test_mode(painter)

        suggestions = self._suggestions[:3] if self._show_all else self._suggestions[:1]
        for index, suggestion in enumerate(suggestions):
            self._paint_suggestion(painter, suggestion, index)

    def _paint_test_mode(self, painter: QPainter) -> None:
        assert self._geometry is not None
        board_rect = self._board_rect()
        offset = self._board_offset()
        cell = self._geometry.cell_size

        painter.setPen(QPen(QColor("#22c55e"), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(board_rect.adjusted(1, 1, -1, -1))

        grid_pen = QPen(QColor(255, 255, 255, 80), 1)
        painter.setPen(grid_pen)
        for index in range(1, 8):
            x = offset.x() + self._geometry.inset + index * cell
            painter.drawLine(
                QPointF(x, board_rect.top()), QPointF(x, board_rect.bottom())
            )
            y = offset.y() + self._geometry.inset + index * cell
            painter.drawLine(
                QPointF(board_rect.left(), y), QPointF(board_rect.right(), y)
            )

        square = chess.E4
        rect = self._square_rect(square)
        fill = QColor("#22c55e")
        fill.setAlpha(90)
        painter.fillRect(rect, fill)
        painter.setPen(QPen(QColor("#22c55e"), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(rect.adjusted(1, 1, -1, -1))

        painter.setPen(QColor("#f5f7fb"))
        font = QFont(self.font())
        font.setPixelSize(max(9, int(cell * 0.18)))
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "e4")

    def _paint_suggestion(
        self, painter: QPainter, suggestion: MoveSuggestion, index: int
    ) -> None:
        assert self._geometry is not None
        try:
            from_square = chess.parse_square(suggestion.uci[:2])
            to_square = chess.parse_square(suggestion.uci[2:4])
        except ValueError:
            return

        from_rect = self._square_rect(from_square)
        to_rect = self._square_rect(to_square)
        color = QColor(_COLORS[min(index, len(_COLORS) - 1)])
        strength = (1.0, 0.7, 0.45)[min(index, 2)]
        alpha = int(self._opacity * strength)

        from_fill = QColor(color)
        from_fill.setAlpha(max(20, int(alpha * 0.45)))
        to_fill = QColor(color)
        to_fill.setAlpha(max(40, int(alpha * 0.8)))
        painter.fillRect(from_rect, from_fill)
        painter.fillRect(to_rect, to_fill)

        border = QColor(color)
        border.setAlpha(min(255, alpha + 50))
        pen = QPen(border, max(2.0, self._geometry.cell_size * 0.045))
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(from_rect.adjusted(1, 1, -1, -1))
        painter.drawRect(to_rect.adjusted(1, 1, -1, -1))

        self._draw_arrow(
            painter,
            from_rect.center(),
            to_rect.center(),
            color,
            alpha,
            self._geometry.cell_size,
        )
        self._draw_badge(painter, to_rect, index + 1, color)

    def _draw_arrow(
        self,
        painter: QPainter,
        start: QPointF,
        end: QPointF,
        color: QColor,
        alpha: int,
        cell: float,
    ) -> None:
        dx = end.x() - start.x()
        dy = end.y() - start.y()
        if abs(dx) < 0.01 and abs(dy) < 0.01:
            return

        line_color = QColor(color)
        line_color.setAlpha(min(255, alpha + 70))
        pen = QPen(line_color, max(3.0, cell * 0.08))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(start, end)

        head = max(8.0, cell * 0.24)
        angle = math.atan2(dy, dx)
        left = QPointF(
            end.x() - math.cos(angle - math.pi / 6) * head,
            end.y() - math.sin(angle - math.pi / 6) * head,
        )
        right = QPointF(
            end.x() - math.cos(angle + math.pi / 6) * head,
            end.y() - math.sin(angle + math.pi / 6) * head,
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(line_color)
        painter.drawPolygon(QPolygonF([end, left, right]))

    def _draw_badge(
        self,
        painter: QPainter,
        rect: QRectF,
        number: int,
        color: QColor,
    ) -> None:
        cell = rect.width()
        radius = max(6.0, cell * 0.11)
        center = QPointF(rect.left() + radius + 3, rect.top() + radius + 3)
        badge = QRectF(
            center.x() - radius,
            center.y() - radius,
            radius * 2,
            radius * 2,
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawEllipse(badge)
        painter.setPen(QColor("#0b0d12"))
        font = QFont(self.font())
        font.setPixelSize(max(7, int(radius * 1.1)))
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, str(number))