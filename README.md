# Chess Assistant

A desktop chess assistant for Windows and Linux. It watches a chess board on
screen, turns the position into FEN, asks Stockfish for the three best moves,
and draws them on a transparent overlay that clicks through to the chess site.

The player still makes every move manually. The application only suggests
moves; it does not interact with the chess website or play on the user's behalf.

## Current status

The application shell and the full capture-to-overlay pipeline are working:

- Qt 6 control panel and transparent, click-through overlay
- drag-to-calibrate board selection with a live 8x8 grid
- periodic screen capture with change detection and a confirmation delay
- 64-square board splitter and a pluggable piece predictor
- FEN construction with orientation, side to move, castling and en passant
- Stockfish integration with `MultiPV=3` (top three candidate moves)
- mock capture, mock predictor and mock engine for development without assets
- unit and UI tests

Two pieces are intentionally still placeholders:

| Piece | Status |
|---|---|
| Piece classifier | `MockPiecePredictor` returns the starting position. A trained checkpoint and its architecture are not in the repository yet. |
| Stockfish | Auto-detected from `assets/engines/` or `PATH`; if missing, the app uses a legal-move mock engine. |

Real screen capture works on Windows and Linux X11/XWayland. Native Wayland
does not allow the `mss` capture backend to read the screen, so the app falls
back to demo mode there. See [Wayland](#wayland) below.

## Features

- **Calibration** – drag a square around the board, press `Enter`, and the
  rectangle is stored in both Qt logical and capture (physical) pixels. `F`
  flips the board orientation, arrow keys nudge the selection, and `Esc`
  cancels.
- **Live analysis** – the board is checked every 2 seconds. A change triggers
  a second capture after a short delay; only a stable position is analysed.
- **Top three moves** – Stockfish runs with `MultiPV=3`, so the panel and the
  overlay show the three best first moves, not three moves of one line.
- **Overlay** – highlights the from/to squares, draws an arrow, and adds a
  rank badge for each suggestion. The window is frameless, always on top and
  transparent to mouse input.
- **Mock mode** – `--mock` uses a synthetic board, the mock predictor and the
  mock engine. This is useful for UI work and for Wayland sessions.

## Requirements

- Python 3.11 or newer (the project is tested with Python 3.14)
- Windows 10/11, or Linux with X11/XWayland
- A chess board that is fully visible and axis-aligned on screen

Python dependencies are split by purpose:

| File | Use |
|---|---|
| `requirements.txt` | Application runtime and packaging |
| `requirements-train.txt` | Dataset work, training and notebooks |
| `requirements-dev.txt` | Runtime plus tests, linting and PyInstaller |

## Setup

### Windows

```powershell
git clone https://github.com/abdo12223/chess.git
cd chess

py -3 -m venv .venv
.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Linux

```bash
git clone https://github.com/abdo12223/chess.git
cd chess

python3 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
pip install -r requirements.txt
```

On a minimal Linux desktop you may also need the usual Qt/X11 runtime
libraries provided by your distribution (for example `libxcb` packages). The
PySide6 wheel bundles Qt itself, but not the system X11 libraries.

### Stockfish

Stockfish is a separate executable and is not installed by `pip`.

1. Download a Stockfish build for your platform.
2. Put the binary in `assets/engines/` (for example
   `assets/engines/stockfish.exe` on Windows or
   `assets/engines/stockfish-ubuntu-x86-64-avx2` on Linux), **or** install it
   on `PATH`.

The app looks for `stockfish`, `stockfish.exe`, any executable whose name
starts with `stockfish` in `assets/engines/`, and finally `stockfish` on
`PATH`. You can also set an explicit path in `config/app_settings.json`:

```json
{
  "engine_path": "/absolute/path/to/stockfish"
}
```

On Linux, make sure the downloaded binary is executable:

```bash
chmod +x assets/engines/stockfish-*
```

### Piece model

There is no checkpoint in `assets/models/` yet, so the running application
uses `MockPiecePredictor`. The inference wrapper in
`src/ml/predictor.py` (`TorchPiecePredictor`) is ready for a model that accepts
a `(N, 3, 64, 64)` batch and returns class logits in the order defined by
`src/ml/labels.py`. A checkpoint loader and the matching architecture will be
added when training produces a checkpoint.

## Running

```bash
# Windows
.venv\Scripts\python main.py

# Linux
.venv/bin/python main.py
```

Force demo mode at any time:

```bash
.venv/bin/python main.py --mock
```

### First run

1. Start the app. The control panel appears near the top-right of the primary
   screen.
2. Press **Calibrate board** (or `Ctrl+R`) and drag a square around the chess
   board. Press `Enter` to confirm. If the board is flipped, press `F` before
   confirming.
3. Set **Side to move** and **Board view**. The board view must match the
   orientation used during calibration.
4. Press **Start** (or `Ctrl+Space`). The overlay appears over the board and
   the panel shows the detected FEN and the top three moves.
5. Use **Analyse now** to force an immediate capture, for example after a move
   that the change detector missed.

The panel remembers calibration and settings in `config/calibration.json` and
`config/app_settings.json`. Both files are local and gitignored.

### Overlay controls

| Control | Effect |
|---|---|
| Opacity slider | Changes the overlay fill and border opacity |
| Show all 3 moves | Toggles between all three suggestions and only the best one |
| Always on top | Keeps the control panel above other windows |
| Demo mode | Uses the synthetic board instead of screen capture |

## Wayland

Native Wayland sessions restrict screen capture. In that case:

- the app detects Wayland and switches to demo mode automatically;
- `mss` would otherwise return an all-black frame.

To use real capture on a Wayland desktop, run the app through XWayland:

```bash
QT_QPA_PLATFORM=xcb .venv/bin/python main.py
```

This works for XWayland windows. Native Wayland windows still need a portal or
PipeWire-based capture backend, which is not implemented in this version.
Always-on-top and click-through behaviour also depends on the compositor; use
X11/XWayland when you need reliable overlay behaviour.

## Project layout

```text
.
├── assets/
│   ├── engines/       # Stockfish binary (local, not committed)
│   └── models/        # Trained checkpoint (local, not committed)
├── config/            # Settings, calibration and logging paths
├── docs/              # Architecture notes
├── src/
│   ├── chess_logic/   # Board/FEN construction and Stockfish integration
│   ├── core/          # Pipeline, worker, controller and shared types
│   ├── ml/            # Model labels, transforms and predictor wrappers
│   ├── ui/            # Qt control panel, calibrator and overlay
│   ├── utils/         # Logging and platform backends
│   └── vision/        # Capture geometry, splitting and change detection
├── tests/             # Unit and UI tests
├── training/          # Dataset, training and evaluation scripts
├── main.py            # Application entry point
└── requirements*.txt
```

More detail is available in [the architecture notes](docs/ARCHITECTURE.md).

## Tests and lint

Tests run without a display by using Qt's `offscreen` platform:

```bash
.venv/bin/pytest
.venv/bin/ruff check config src tests main.py
```

## Known limitations

- The side to move is set manually. There is no move-history or turn inference
  yet.
- Castling rights are inferred from the king and rook home squares. En
  passant is not detected from a screenshot.
- The board must be fully visible, axis-aligned and not covered by another
  window.
- The overlay is excluded from capture on Windows 10 2004+; on Linux it is
  hidden for the duration of each capture, which can cause a brief flicker.
- The real piece classifier and real Stockfish analysis are blocked until a
  checkpoint and an engine binary are provided.
- Native Wayland capture is not supported.

## License

A license has not been added yet. Until one is chosen and included in the
repository, the project should be treated as all rights reserved.
