import numpy as np
import pytest

from src.vision.board_splitter import BoardSplitter


def test_split_returns_64_squares_in_reading_order():
    board = np.zeros((640, 640, 3), dtype=np.uint8)
    cell = 80
    for row in range(8):
        for col in range(8):
            board[row * cell : (row + 1) * cell, col * cell : (col + 1) * cell] = (
                row * 8 + col
            )

    squares = BoardSplitter(inset_ratio=0.0).split(board)

    assert len(squares) == 64
    assert all(square.shape == (80, 80, 3) for square in squares)
    assert int(squares[0][0, 0, 0]) == 0
    assert int(squares[-1][0, 0, 0]) == 63
    assert int(squares[8][0, 0, 0]) == 8


def test_inset_crops_each_square():
    board = np.zeros((640, 640, 3), dtype=np.uint8)
    squares = BoardSplitter(inset_ratio=0.1).split(board)
    assert all(square.shape == (64, 64, 3) for square in squares)


def test_rejects_bad_input():
    with pytest.raises(ValueError):
        BoardSplitter().split(np.zeros((640, 640), dtype=np.uint8))

    with pytest.raises(ValueError):
        BoardSplitter().split(np.zeros((4, 4, 3), dtype=np.uint8))

    with pytest.raises(ValueError):
        BoardSplitter(inset_ratio=0.6)
