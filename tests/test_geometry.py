import chess
from PySide6.QtCore import QPointF, QRectF

from src.vision.geometry import BoardGeometry, find_monitor_for_screen, make_calibration


def test_white_orientation_mapping():
    geometry = BoardGeometry(
        logical_rect=QRectF(100, 50, 800, 800),
        physical_rect=(125, 62, 1000, 1000),
        orientation="white",
    )

    assert geometry.cell_size == 100
    assert geometry.square_rect(chess.E2) == QRectF(400, 600, 100, 100)
    assert geometry.square_rect(chess.E4) == QRectF(400, 400, 100, 100)
    assert geometry.square_rect(chess.A8) == QRectF(0, 0, 100, 100)
    assert geometry.square_rect(chess.H1) == QRectF(700, 700, 100, 100)


def test_black_orientation_flips_board():
    geometry = BoardGeometry(
        logical_rect=QRectF(0, 0, 800, 800),
        physical_rect=(0, 0, 800, 800),
        orientation="black",
    )

    assert geometry.square_rect(chess.E2) == QRectF(300, 100, 100, 100)
    assert geometry.square_rect(chess.E4) == QRectF(300, 300, 100, 100)
    assert geometry.square_rect(chess.A8) == QRectF(700, 700, 100, 100)


def test_square_at_round_trip():
    for orientation in ("white", "black"):
        geometry = BoardGeometry(
            logical_rect=QRectF(0, 0, 800, 800),
            physical_rect=(0, 0, 800, 800),
            orientation=orientation,
        )
        for square in (chess.A1, chess.E4, chess.H8, chess.D5):
            center = geometry.square_center(square)
            assert geometry.square_at(center) == square

    assert geometry.square_at(QPointF(-10, -10)) is None
    assert geometry.square_at(QPointF(900, 900)) is None


def test_make_calibration_converts_to_physical_pixels():
    calibration = make_calibration(
        logical_origin=(0, 0),
        local_rect=QRectF(100, 50, 800, 800),
        dpr=1.25,
        monitor={"left": 0, "top": 0, "width": 1920, "height": 1080},
        screen_name="DISPLAY1",
        orientation="white",
    )

    assert calibration.logical_x == 100
    assert calibration.logical_y == 50
    assert calibration.logical_size == 800
    assert calibration.physical_x == 125
    assert calibration.physical_y == 62
    assert calibration.physical_size == 1000


def test_make_calibration_forces_square():
    calibration = make_calibration(
        logical_origin=(0, 0),
        local_rect=QRectF(10, 20, 800, 500),
        dpr=1.0,
        monitor={"left": 0, "top": 0},
        screen_name="screen",
        orientation="white",
    )
    assert calibration.logical_size == 500


def test_find_monitor_for_screen_by_size_and_name():
    monitors = [
        {"left": 0, "top": 0, "width": 3840, "height": 1080},
        {"left": 0, "top": 0, "width": 1920, "height": 1080, "output": "eDP-1"},
        {"left": 1920, "top": 0, "width": 1920, "height": 1080, "output": "HDMI-1"},
    ]

    monitor = find_monitor_for_screen("eDP-1", 1920, 1080, 1.0, monitors)
    assert monitor is not None
    assert monitor["output"] == "eDP-1"

    scaled = find_monitor_for_screen("HDMI-1", 1280, 720, 1.5, monitors)
    assert scaled is not None
    assert scaled["output"] == "HDMI-1"


def test_find_monitor_for_screen_handles_missing_size_keys():
    assert find_monitor_for_screen("screen", 100, 100, 1.0, [{}]) is None
