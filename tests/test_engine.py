import os

import chess
import pytest

from src.chess_logic import stockfish_engine
from src.core.worker import MockEngine


def test_mock_engine_returns_three_legal_moves():
    engine = MockEngine()
    suggestions = engine.analyse_top_moves(chess.STARTING_FEN, multipv=3)
    assert len(suggestions) == 3
    board = chess.Board(chess.STARTING_FEN)
    for suggestion in suggestions:
        move = chess.Move.from_uci(suggestion.uci)
        assert move in board.legal_moves
        assert suggestion.san
        assert suggestion.rank in (1, 2, 3)


def test_mock_engine_respects_multipv():
    suggestions = MockEngine().analyse_top_moves(chess.STARTING_FEN, multipv=1)
    assert len(suggestions) == 1


def test_find_engine_path_accepts_release_archive_name(tmp_path, monkeypatch):
    binary = tmp_path / "stockfish-ubuntu-x86-64-avx2"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)

    monkeypatch.setattr(stockfish_engine, "ENGINE_DIR", tmp_path)
    monkeypatch.setattr(stockfish_engine.shutil, "which", lambda _name: None)

    assert stockfish_engine.find_engine_path() == binary


def test_find_engine_path_returns_none_for_bad_explicit_path(tmp_path):
    assert stockfish_engine.find_engine_path(tmp_path / "missing") is None


@pytest.mark.skipif(os.name == "nt", reason="the Windows binary is valid there")
def test_find_engine_path_skips_windows_binary_on_posix(tmp_path, monkeypatch):
    windows_binary = tmp_path / "stockfish.exe"
    windows_binary.write_text("not runnable on this platform", encoding="utf-8")

    linux_binary = tmp_path / "stockfish-linux-x86-64-universal"
    linux_binary.write_text("#!/bin/sh\n", encoding="utf-8")
    linux_binary.chmod(0o755)

    monkeypatch.setattr(stockfish_engine, "ENGINE_DIR", tmp_path)
    monkeypatch.setattr(stockfish_engine.shutil, "which", lambda _name: None)

    assert stockfish_engine.find_engine_path() == linux_binary


def test_find_engine_path_skips_linux_binary_on_windows(tmp_path, monkeypatch):
    linux_binary = tmp_path / "stockfish-linux-x86-64-universal"
    linux_binary.write_text("", encoding="utf-8")
    linux_binary.chmod(0o755)

    windows_binary = tmp_path / "stockfish-windows-x86-64-universal.exe"
    windows_binary.write_text("", encoding="utf-8")

    monkeypatch.setattr(stockfish_engine, "ENGINE_DIR", tmp_path)
    monkeypatch.setattr(stockfish_engine, "_is_windows", lambda: True)
    monkeypatch.setattr(stockfish_engine.shutil, "which", lambda _name: None)

    assert stockfish_engine.find_engine_path() == windows_binary


def test_find_engine_path_skips_windows_binary_among_release_names_on_linux(
    tmp_path, monkeypatch
):
    linux_binary = tmp_path / "stockfish-linux-x86-64-universal"
    linux_binary.write_text("", encoding="utf-8")
    linux_binary.chmod(0o755)

    windows_binary = tmp_path / "stockfish-windows-x86-64-universal.exe"
    windows_binary.write_text("", encoding="utf-8")

    monkeypatch.setattr(stockfish_engine, "ENGINE_DIR", tmp_path)
    monkeypatch.setattr(stockfish_engine, "_is_windows", lambda: False)
    monkeypatch.setattr(stockfish_engine.shutil, "which", lambda _name: None)

    assert stockfish_engine.find_engine_path() == linux_binary


class FakeSimpleEngine:
    def analyse(self, board, limit, multipv=1):
        moves = [chess.Move.from_uci(uci) for uci in ("e2e4", "d2d4", "g1f3")]
        return [
            {
                "pv": [move],
                "score": chess.engine.PovScore(
                    chess.engine.Cp(35 - index * 20), board.turn
                ),
                "depth": 12,
            }
            for index, move in enumerate(moves[:multipv])
        ]


def test_stockfish_engine_parses_multipv_results():
    engine = stockfish_engine.StockfishEngine(multipv=3)
    engine.engine = FakeSimpleEngine()

    suggestions = engine.analyse_top_moves(chess.STARTING_FEN, multipv=3)

    assert [suggestion.uci for suggestion in suggestions] == ["e2e4", "d2d4", "g1f3"]
    assert [suggestion.san for suggestion in suggestions] == ["e4", "d4", "Nf3"]
    assert [suggestion.score_cp for suggestion in suggestions] == [35, 15, -5]
    assert all(suggestion.depth == 12 for suggestion in suggestions)
