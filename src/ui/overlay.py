"""Transparent, click-through overlay that draws suggested moves on the board."""

from __future__ import annotations

import logging
import math

import chess
from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, Slot
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from src.core.types import AnalysisResult, MoveSuggestion
from src.utils.platform.overlay import NoopOverlayBackend
from src.vision.geometry import BoardGeometry

logger = logging.getLogger(__name__)

_COLORS = ("#22c55e", "#3b82f6", "#f59e0b")


class OverlayWindow(QWidget):
    """Covers the screen transparently and paints arrows over the calibrated board."""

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

    # -------------------------------------------------------------- 1. setup
    def set_board_geometry(self, geometry: BoardGeometry) -> None:
        self._geometry = geometry
        rect = geometry.logical_rect
        screen = QGuiApplication.screenAt(rect.center().toPoint()) or QGuiApplication.primaryScreen()
        if screen is not None:
            self.setGeometry(screen.geometry())
        else:
            self.setGeometry(round(rect.x()), round(rect.y()), max(1, round(rect.width())), max(1, round(rect.height())))
        self.update()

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

    # ---------------------------------------------- 2. hide/show for capture
    def showEvent(self, event) -> None:
        super().showEvent(event)
        logger.debug("Overlay SHOW geo=%s", self.geometry())
        try:
            self._platform.apply(self)
            self._platform.exclude_from_capture(self)
        except Exception:
            logger.exception("Could not apply overlay platform settings")
        self.raise_()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        logger.debug("Overlay HIDE")

    @Slot()
    def hide_for_capture(self) -> None:
        if self._capture_restore_allowed and self.isVisible():
            self._was_visible_for_capture = True
            self.hide()

    @Slot()
    def show_after_capture(self) -> None:
        if not self._capture_restore_allowed:
            self._was_visible_for_capture = False
            return
        if self._was_visible_for_capture:
            self._was_visible_for_capture = False
            self.show()
            self.raise_()

    def set_capture_restore_allowed(self, allowed: bool) -> None:
        self._capture_restore_allowed = bool(allowed)
        if not allowed:
            self._was_visible_for_capture = False

    def cancel_capture_restore(self) -> None:
        self._was_visible_for_capture = False

    # ------------------------------------------------------------ 3. drawing
    def _board_offset(self) -> QPointF:
        assert self._geometry is not None
        return self._geometry.logical_rect.topLeft() - QPointF(self.mapToGlobal(QPoint(0, 0)))

    def _square_rect(self, square: int) -> QRectF:
        assert self._geometry is not None
        return self._geometry.square_rect(square).translated(self._board_offset())

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Clear previous frame to full transparency
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

        if self._geometry is None:
            return
        if self._test_mode:
            self._paint_preview_grid(painter)

        limit = 3 if self._show_all else 1
        for index, suggestion in enumerate(self._suggestions[:limit]):
            self._paint_suggestion(painter, suggestion, index)

    def _paint_preview_grid(self, painter: QPainter) -> None:
        assert self._geometry is not None
        offset = self._board_offset()
        board_rect = QRectF(offset, self._geometry.logical_rect.size())
        cell = self._geometry.cell_size

        # Outer green border + 8x8 grid
        painter.setPen(QPen(QColor("#22c55e"), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(board_rect.adjusted(1, 1, -1, -1))

        painter.setPen(QPen(QColor(255, 255, 255, 80), 1))
        for i in range(1, 8):
            x = offset.x() + self._geometry.inset + i * cell
            y = offset.y() + self._geometry.inset + i * cell
            painter.drawLine(QPointF(x, board_rect.top()), QPointF(x, board_rect.bottom()))
            painter.drawLine(QPointF(board_rect.left(), y), QPointF(board_rect.right(), y))

        # Highlight e4 as a visual alignment check
        rect = self._square_rect(chess.E4)
        fill = QColor("#22c55e")
        fill.setAlpha(90)
        painter.fillRect(rect, fill)
        painter.setPen(QPen(QColor("#22c55e"), 2))
        painter.drawRect(rect.adjusted(1, 1, -1, -1))

        font = QFont(self.font())
        font.setPixelSize(max(9, int(cell * 0.18)))
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("#f5f7fb"))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "e4")

    def _paint_suggestion(self, painter: QPainter, suggestion: MoveSuggestion, index: int) -> None:
        assert self._geometry is not None
        try:
            from_sq = chess.parse_square(suggestion.uci[:2])
            to_sq = chess.parse_square(suggestion.uci[2:4])
        except ValueError:
            return

        from_rect = self._square_rect(from_sq)
        to_rect = self._square_rect(to_sq)
        color = QColor(_COLORS[min(index, len(_COLORS) - 1)])
        strength = (1.0, 0.7, 0.45)[min(index, 2)]
        alpha = int(self._opacity * strength)

        # Fill source & destination squares
        for rect, factor, min_alpha in ((from_rect, 0.45, 20), (to_rect, 0.8, 40)):
            fill = QColor(color)
            fill.setAlpha(max(min_alpha, int(alpha * factor)))
            painter.fillRect(rect, fill)

        # Borders around both squares
        border = QColor(color)
        border.setAlpha(min(255, alpha + 50))
        painter.setPen(QPen(border, max(2.0, self._geometry.cell_size * 0.045)))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(from_rect.adjusted(1, 1, -1, -1))
        painter.drawRect(to_rect.adjusted(1, 1, -1, -1))

        self._draw_arrow(painter, from_rect.center(), to_rect.center(), color, alpha, self._geometry.cell_size)
        self._draw_badge(painter, to_rect, index + 1, color)

    def _draw_arrow(
        self, painter: QPainter, start: QPointF, end: QPointF, color: QColor, alpha: int, cell: float
    ) -> None:
        dx, dy = end.x() - start.x(), end.y() - start.y()
        if abs(dx) < 0.01 and abs(dy) < 0.01:
            return

        line_color = QColor(color)
        line_color.setAlpha(min(255, alpha + 70))
        pen = QPen(line_color, max(3.0, cell * 0.08))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawLine(start, end)

        head = max(8.0, cell * 0.24)
        angle = math.atan2(dy, dx)
        left = QPointF(end.x() - math.cos(angle - math.pi / 6) * head, end.y() - math.sin(angle - math.pi / 6) * head)
        right = QPointF(end.x() - math.cos(angle + math.pi / 6) * head, end.y() - math.sin(angle + math.pi / 6) * head)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(line_color)
        painter.drawPolygon(QPolygonF([end, left, right]))

    def _draw_badge(self, painter: QPainter, rect: QRectF, number: int, color: QColor) -> None:
        radius = max(6.0, rect.width() * 0.11)
        badge = QRectF(rect.left() + 3, rect.top() + 3, radius * 2, radius * 2)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawEllipse(badge)

        font = QFont(self.font())
        font.setPixelSize(max(7, int(radius * 1.1)))
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("#0b0d12"))
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, str(number))
