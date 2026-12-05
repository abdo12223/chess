# Architecture

The application is a Qt 6 desktop app built from three loosely coupled parts:

1. **UI** – a control panel, a calibration window and a transparent overlay.
2. **Processing** – capture, change detection, square splitting, inference and
   FEN construction.
3. **Engine** – Stockfish (or a mock) asked for the top three moves.

The UI never blocks on capture or engine work. A worker object owns the capture
loop and the engine and runs in a dedicated `QThread`.

## Data flow

```text
QTimer (worker thread)
    │
    ▼
CaptureBackend.capture(physical_rect)
    │
    ▼
ChangeDetector.detect_change(frame)
    │  stable frame only
    ▼
BoardSplitter.split(frame)  ──►  64 × (H, W, 3) BGR squares
    │
    ▼
PiecePredictor.predict(squares)  ──►  64 × SquarePrediction
    │
    ▼
BoardStateBuilder.build_board(...)  ──►  chess.Board
    │
    ▼
chess.Board.fen()
    │
    ▼
Engine.analyse_top_moves(fen, multipv=3)  ──►  MoveSuggestion[3]
    │
    ▼
AnalysisResult  ──►  ControlPanel + OverlayWindow
```

A FEN-keyed cache avoids re-running the engine when the board has not changed.

## Coordinate systems

There are three coordinate spaces, and mixing them is the easiest way to draw
the overlay in the wrong place:

| Space | Unit | Used by |
|---|---|---|
| Physical pixels | real screen pixels | `mss` capture rectangle, `BoardCalibration` |
| Qt logical pixels | device-independent pixels | window geometry, painting, calibration selection |
| Board-local pixels | 0..size inside the overlay | `BoardGeometry.square_rect()` |

`BoardCalibration` stores both the logical rectangle and the physical capture
rectangle, plus the screen name and device pixel ratio. `BoardGeometry` is the
single source of truth for mapping a chess square to an overlay rectangle and
back.

On a high-DPI screen, Qt may report a logical size of 1920×1080 while the
screen is physically 3840×2160. The calibration window works in logical pixels;
`make_calibration()` multiplies by the screen's device pixel ratio to produce
the physical capture rectangle. `find_monitor_for_screen()` matches the Qt
screen to the `mss` monitor by physical size and, when possible, by output name.

The calibration selection is forced to a square because a chess board is
square. The shorter side of the drag wins.

## Threading model

- **Main thread** – `QApplication`, `ControlPanel`, `CalibrationWindow`,
  `OverlayWindow`, and `AppController`.
- **Worker thread** – `AnalysisWorker`, which owns the `QTimer`, the capture
  backend, the predictor and the engine.

The worker communicates with the UI only through signals:

| Signal | Purpose |
|---|---|
| `status_changed(state, message)` | Update the status dot and detail text |
| `observation_ready(BoardObservation)` | Show the detected FEN and confidence |
| `analysis_ready(AnalysisResult)` | Show suggestions and timings |
| `error_occurred(message)` | Show a recoverable error |
| `capture_starting()` / `capture_finished()` | Hide/show the overlay around a grab |

`worker.finished` is connected to `QThread.quit` with a direct connection so
the event loop exits even while the main thread is blocked in
`stop_watching()`.

The capture loop is a single-shot `QTimer`, not a `while` loop. Each tick
captures one frame and schedules the next tick. A board change schedules a
short confirmation tick; if the next frame is stable, the position is
analysed. This prevents the engine from running on a half-finished animation.

## Board geometry and FEN

`BoardStateBuilder` receives the 64 predictions in screen reading order
(top-left to bottom-right). The orientation decides how that order maps to
chess squares:

- **White at bottom** – row 0 is rank 8, column 0 is file A.
- **Black at bottom** – row 0 is rank 1, column 0 is file H.

The builder creates a `chess.Board`, sets the side to move, and fills in:

- **Castling rights** – inferred from kings and rooks on their home squares.
  This is a heuristic: a screenshot cannot tell whether a piece moved and came
  back.
- **En passant** – optional; not inferred from the screenshot.
- **Halfmove clock / fullmove number** – defaults, or supplied by the caller.

`board.is_valid()` rejects positions with missing kings, too many pieces,
pawns on the back rank, and similar impossible states. Invalid positions are
shown with a human-readable reason and are not sent to the engine.

## Engine

`StockfishEngine` wraps `chess.engine.SimpleEngine`:

- finds a binary in `assets/engines/` or on `PATH`;
- configures `Hash` and optional `Threads`;
- runs `analyse(..., multipv=3)`;
- returns one `MoveSuggestion` per PV line, with SAN, UCI, score, mate score,
  depth and the first moves of the PV.

`MockEngine` returns legal moves in a fixed preference order so the UI can be
developed without Stockfish. It never claims to be a real evaluation.

The engine runs in the worker thread. If it is missing or fails to start, the
controller falls back to `MockEngine` and labels it clearly in the panel.

## Platform layer

`create_platform()` chooses a capture backend and an overlay backend.

| Platform | Capture | Overlay |
|---|---|---|
| Windows | `mss` | `WDA_EXCLUDEFROMCAPTURE` + native click-through styles |
| Linux X11 / XWayland | `mss` | hidden during capture |
| Native Wayland | unavailable (demo mode) | hidden during capture |
| `--mock` | synthetic checkerboard | no-op |

On Windows the overlay uses `SetWindowDisplayAffinity` with
`WDA_EXCLUDEFROMCAPTURE`, so it is not part of the screenshot. On Linux the
overlay is hidden for the duration of the grab. The worker emits
`capture_starting` and waits briefly before calling `mss`; the UI thread hides
the overlay and then shows it again after `capture_finished`.

The Windows helper uses pointer-sized `GetWindowLongPtrW` /
`SetWindowLongPtrW` signatures so it is safe on 64-bit Python.

## UI structure

| File | Responsibility |
|---|---|
| `src/ui/control_panel.py` | Status, FEN, confidence, top-three rows, settings |
| `src/ui/calibrator.py` | Fullscreen drag selection, grid, orientation flip, nudging |
| `src/ui/overlay.py` | Frameless click-through painter for squares, arrows and badges |
| `src/ui/widgets.py` | Status dot, move row and score formatting |
| `src/ui/theme.qss` | Dark Qt stylesheet |

The control panel is a normal window. The overlay is a `Qt.Tool` window with
`WindowTransparentForInput`, `WindowDoesNotAcceptFocus` and a translucent
background. It is positioned exactly over the calibrated board and paints in
board-local coordinates.

## Extension points

- **Real classifier** – implement a checkpoint loader in `src/ml/predictor.py`
  and use `TorchPiecePredictor` in `AppController.start_watching()`. The model
  must output logits in `CLASS_NAMES` order and accept `(N, 3, 64, 64)`.
- **Board auto-detection** – the old OpenCV selector in
  `src/vision/board_detector.py` is kept as a development tool. A detector
  could replace the manual calibration step by producing a
  `BoardCalibration`.
- **Turn inference** – compare consecutive FENs and use move history to infer
  the side to move automatically. The current UI sets it manually.
- **Native Wayland capture** – implement a portal/PipeWire backend behind the
  `CaptureBackend` protocol and return it from `create_platform()`.
- **Packaging** – `packaging/` is reserved for PyInstaller specs and installer
  assets.

## Testing

- `tests/test_geometry.py` – square mapping, DPR conversion, monitor matching.
- `tests/test_board_splitter.py` – reading order, inset, bad input.
- `tests/test_board_state_builder.py` – starting FEN, orientation, clocks,
  invalid positions.
- `tests/test_pipeline.py` – end-to-end mock pipeline and engine cache.
- `tests/test_config_store.py` – JSON round trips and invalid-file fallback.
- `tests/test_predictor.py`, `tests/test_engine.py` – mock implementations.
- `tests/test_ui.py` – Qt widget construction and overlay painting.

Tests set `QT_QPA_PLATFORM=offscreen` in `tests/conftest.py`, so they run on a
headless machine.
