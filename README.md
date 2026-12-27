<div align="center">

<img src="docs/media/banner.svg" alt="Chess Assistant — reads the board on your screen and draws Stockfish's best moves on it" width="100%">

# Chess Assistant

**Turn any 2D chessboard on your screen into a live analysis board.**

Chess Assistant watches the board you select, classifies all 64 squares with a trained ResNet-18 neural network, rebuilds the position as a FEN, and draws Stockfish's top three moves directly over the board — on any website, desktop viewer, or video stream.

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Windows](https://img.shields.io/badge/Windows-10%20%2F%2011-0078D4?logo=windows)](#install)
[![Linux](https://img.shields.io/badge/Linux-X11%20%2F%20Wayland-FCC624?logo=linux&logoColor=black)](#install)
[![UI](https://img.shields.io/badge/UI-PySide6%20(Qt%206)-41CD52?logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)
[![Classifier](https://img.shields.io/badge/Classifier-ResNet--18-EE4C2C?logo=pytorch&logoColor=white)](#model-dataset--robustness)
[![Engine](https://img.shields.io/badge/Engine-Stockfish-22C55E)](https://stockfishchess.org/)

[Features](#features) · [Install](#install) · [Usage](#usage) · [Architecture](#architecture) · [Model & Data](#model-dataset--robustness) · [Limitations](#known-limitations)

</div>

<!-- DEMO_VIDEO: in GitHub's web editor, drag demo.mp4 here, then add a "## Demo video" heading above the generated link and one line saying where the board in the video comes from. -->

## The app in one picture

<img src="docs/media/overlay-midgame.png" alt="Chess Assistant analysing a mid-game position: green, blue, and amber move arrows over the board with the control panel listing the top three moves and evaluations" width="100%">

<p align="center"><sub><em>Green (#1), blue (#2) and amber (#3) arrows over the board, with the matching moves, evaluations and search depth in the panel. The board in these screenshots is composed from the repository's own dataset squares, so it demonstrates the pipeline rather than accuracy on unseen boards.</em></sub></p>

> [!IMPORTANT]
> **Fair-Play & Educational Notice:** Chess Assistant only reads pixels and draws suggestions. It never clicks, types, injects scripts or plays a move for you. Always follow the fair-play rules of any platform you use it on.

## Features

- ♟️ **Any 2D board:** reads pixels instead of HTML, so it works with any board viewer, study page or video.
- 🏹 **Top-3 arrows:** Stockfish's three best moves drawn on the board in green, blue and amber.
- 🧠 **Own ResNet-18:** trained by this project on 7,173 labelled squares; the checkpoint ships inside the repo.
- ⚡ **Background thread:** capture, inference and engine search run off the UI thread, with position caching.
- 🧭 **Auto turn tracking:** infers whose turn it is from legal moves and skips the engine on the opponent's move.
- 🔧 **HiDPI calibration:** drag a box, flip it (`F`) and nudge it by 1 px or 10 px.
- 🖥️ **Windows & Linux:** `mss` on Windows and X11, the desktop portal on Wayland; everything runs locally.
- 📋 **One-click FEN:** copy the detected position at any time, and check the rotating logs.
- 🧪 **Offline demo mode:** `--mock` runs the whole interface with no board, model or Stockfish.

## Why This Project?

Most chess tools either force you to enter moves manually or rely on browser extensions tied to one website's DOM. Chess Assistant solves this visually at the OS level:

| Problem | How Chess Assistant solves it |
|---|---|
| **Website lock-in & fragile DOM scraping** | Reads pixels directly using a 13-class ResNet-18 classifier (6 white pieces + 6 black pieces + empty). |
| **Frozen UI during ML & engine search** | Runs the whole cycle on a dedicated `QThread` with change detection and position caching. |
| **Overlay drift across monitors & scaling** | Separates physical pixels, Qt logical pixels and board-local coordinates via `BoardGeometry`. |
| **Linux Wayland capture restrictions** | Uses the XDG Desktop Portal + PipeWire + GStreamer alongside `mss` for Windows and X11. |
| **Wasted engine runs on the opponent's turn** | `TurnTracker` compares consecutive board states through legal moves before querying Stockfish. |

## Install

**Prerequisites:** Python **3.10+** (tested with 3.12), Git, **Windows 10/11** or **Linux (X11/Wayland)**, and a Stockfish binary (skip Stockfish if you only want the `--mock` demo mode). An NVIDIA GPU with CUDA is optional; the CPU handles 64 squares comfortably.

**1. Clone and set up a virtual environment**

```bash
git clone https://github.com/abdo12223/chess.git
cd chess
```

**Windows (PowerShell):**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

> If PowerShell blocks script activation, run `.\.venv\Scripts\activate.bat` in Command Prompt (`cmd`), or execute `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once in PowerShell.

**Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

**2. Add Stockfish** — binaries are not bundled in the repository. Download the build matching your OS and CPU from [stockfishchess.org/download](https://stockfishchess.org/download/) or the [official GitHub releases](https://github.com/official-stockfish/Stockfish/releases). The app checks `assets/engines/` first (`stockfish` / `stockfish.exe`, then the first filename starting with `stockfish`), and falls back to `PATH`:

| Operating system | Put the binary in `assets/engines/` (recommended) | Or install on `PATH` |
|---|---|---|
| **Windows** | `assets/engines/stockfish.exe` (or `stockfish-windows-x86-64-avx2.exe`) | — |
| **Linux** | `assets/engines/stockfish-ubuntu-x86-64-avx2`, then `chmod +x assets/engines/stockfish*` | `sudo apt install stockfish` / `sudo dnf install stockfish` |

**3. Run**

```bash
python main.py
```

**4. No board, no model, no Stockfish? Try the demo**

```bash
python main.py --mock
```

Demo mode feeds the app a synthetic checkerboard, mock piece predictions and mock legal moves so you can explore the full workflow anywhere.

<details>
<summary><strong>Linux on Wayland &amp; X11 troubleshooting</strong> — portal packages and <code>xcb</code></summary>

On **X11**, capture uses `mss` and needs no extra packages. On **Wayland**, capture goes through the XDG Desktop Portal and PipeWire (via `jeepney` and GStreamer). If they are missing, the app warns and falls back to demo mode:

```bash
# Ubuntu / Debian
sudo apt update
sudo apt install xdg-desktop-portal xdg-desktop-portal-gnome pipewire gstreamer1.0-plugins-base gstreamer1.0-pipewire gstreamer1.0-tools
# Fedora
sudo dnf install xdg-desktop-portal xdg-desktop-portal-gnome pipewire gstreamer1-plugins-base pipewire-gstreamer gstreamer1-plugins-good
```

- When prompted by your desktop, share the monitor showing the chessboard. Supported desktops reuse a restore token saved in `config/` so you are not asked every time.
- On Wayland sessions, `src/app.py` automatically prefers XWayland (`xcb`) for window management when available, and clears OpenCV's `cv2` Qt plugin path before creating the Qt application.
- For X11/XWayland troubleshooting, check `DISPLAY` and force `xcb` explicitly:

```bash
QT_QPA_PLATFORM=xcb python main.py
```

</details>

## Usage

| 1. Calibrate | 2. Analyse |
|:---:|:---:|
| <img src="docs/media/calibration.png" alt="Fullscreen calibration view: a green selection box dragged around the chessboard, with the rest of the screen dimmed" width="100%"> | <img src="docs/media/overlay-start.png" alt="Starting position analysed: green, blue and amber arrows over the board with the control panel listing the top three moves" width="100%"> |
| Press `Ctrl + R`, drag a square around the 8×8 board, and confirm with `Enter`. | Press `Ctrl + Space`. Green, blue and amber arrows show the top three moves. |

1. Launch `python main.py` and click **Calibrate board** (or press `Ctrl + R`).
2. Drag a box around the full 8×8 board. Press `F` if playing Black, fine-tune with the arrow keys, and press `Enter` to confirm.
3. Choose **My color** (White / Black) and the **Board view**, then click **Start** (`Ctrl + Space`).
4. Read the arrows on the board, or the **Top moves** panel: SAN notation, centipawn or mate score, search depth, and the principal variation on hover.
- **Analyse now** forces an immediate re-evaluation; **Copy** puts the detected FEN on your clipboard.
- **Overlay opacity**, **Show all 3 moves**, **Always on top** and **Demo mode (mock capture)** can be toggled live.

<p align="center"><img src="docs/media/demo-mode.png" width="88%" alt="Demo mode panel"></p>

> #### Why can move #1 show a lower score than move #2?
> Stockfish searches under a time limit (1.5 s by default). When time runs out, the lines may have been searched to different depths (shown as `d17`, `d18`, …), so scores from different depths are not strictly comparable.

| Shortcut | Action |
|---|---|
| `Ctrl + R` | Open board calibration |
| `Ctrl + Space` | Start / stop live monitoring |
| `Enter` / `Esc` | Confirm / cancel calibration |
| `F` | Flip board orientation while calibrating |
| `Arrow keys` / `Shift + Arrow keys` | Nudge the calibration box by 1 px / 10 px |

## Architecture

Chess Assistant strictly separates **Frontend (`src/ui/`)**, **Backend (`src/core/backend.py`)** and the **Asynchronous Pipeline (`src/core/pipeline.py`)**, so the interface never freezes during capture, inference or engine search:

```mermaid
flowchart TB
    subgraph MAIN["Main Thread · UI & Control"]
        direction LR
        UI["Frontend · src/ui<br/>ControlPanel · Overlay · Calibrator"]
        C["AppController<br/>Typed Qt Signals"]
        BE["Backend · src/core<br/>ConfigStore · Resolvers"]
        UI <-->|"intents / state"| C <--> BE
    end
    subgraph WORK["Worker QThread · AnalysisWorker + AnalysisPipeline"]
        direction TB
        subgraph P1["Stage 1 · Vision & ML"]
            direction LR
            CAP["1. Capture<br/>mss · portal · mock"] --> CD["2. ChangeDetector<br/>diff >= 0.4% · 400 ms"] --> SP["3. BoardSplitter<br/>64 squares · 3% inset"] --> ML["4. ResNet-18<br/>13 classes · 128×128"]
        end
        subgraph P2["Stage 2 · Chess & Engine"]
            direction LR
            CH["5. BoardStateBuilder<br/>FEN & validation"] --> TT["6. TurnTracker<br/>legal-move inference"] --> CA["7. Position Cache<br/>FEN · turn · castling"] --> SF["8. Stockfish<br/>MultiPV 3 · 1.5 s"]
        end
        ML --> CH
    end
    BE -->|"start / stop / force"| WORK
    SF -->|"AnalysisResult"| UI
```

`tests/test_architecture_separation.py` parses the codebase with Python's `ast` module and fails the test suite if `src/ui/` imports `torch`, `chess.engine`, `src/ml`, `src/chess_logic`, `src/core.backend`, `src/core.worker` or `src/core.pipeline` — or if `src/core/backend.py` imports `PySide6.QtWidgets`, `PySide6.QtGui` or `src.ui`. Full module contracts are documented in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

<details>
<summary><strong>Deep dive: 8-step pipeline, threading model &amp; coordinate spaces</strong></summary>

### Processing cycle (`AnalysisPipeline.analyze()`)

| # | Step | Component | What happens |
|---|---|---|---|
| 1 | Capture | `CaptureBackend` (`src/utils/platform/`) | Grabs the calibrated physical rectangle as one BGR frame. |
| 2 | Change detection | `ChangeDetector` (`src/vision/`) | Thresholds the grayscale diff at `25`, ignores changes below `0.4%` of pixels, and re-captures after a `400 ms` confirmation delay so half-drawn animations are skipped. |
| 3 | Split | `BoardSplitter` (`src/vision/`) | Cuts the frame into 64 squares in reading order with a `3%` inset per edge. |
| 4 | Classify | `TorchPiecePredictor` (`src/ml/`) | ResNet-18 predicts 64 `SquarePrediction` items (label + confidence); board confidence is the minimum over all 64. |
| 5 | Build | `BoardStateBuilder` (`src/chess_logic/`) | Maps predictions into a `chess.Board` respecting orientation, infers castling rights from home squares, and checks `board.is_valid()`. |
| 6 | Turn | `TurnTracker` (`src/chess_logic/`) | Compares consecutive placements via legal moves to infer the side to move; ambiguous changes fall back to **My color**. |
| 7 | Analyse | `StockfishEngine` (`src/chess_logic/`) | Runs only on the user's turn or on **Analyse now**; cached by `(board_fen, turn, castling)`. Restarts automatically if Stockfish exits. |
| 8 | Emit | `AnalysisResult` | Emits a cross-thread signal that updates the control panel and the overlay arrows. |

### Threading & cancellation safety

- **Main thread:** `QApplication`, frontend windows, `ChessAssistantBackend` and `AppController`.
- **Worker thread:** `AnalysisWorker`, a single-shot `QTimer`, the capture backend, the predictor and the Stockfish engine.
- **Generation counter:** `force()` and `stop()` increment a counter checked before emitting, so stale results from superseded cycles are dropped.
- **Shutdown:** `stop_watching()` waits up to 5 s for the worker loop to exit, then requests a thread quit; a thread still running at app shutdown is terminated.

### Coordinate systems

| Space | Unit | Used by |
|---|---|---|
| Physical pixels | Native display pixels | `MssCapture`, `PortalCapture`, `BoardCalibration.physical_rect` |
| Qt logical pixels | Device-independent pixels | `CalibrationWindow`, `OverlayWindow`, `BoardCalibration.logical_rect` |
| Board-local pixels | `0 … board_size` from the board top-left | `BoardGeometry.square_rect()`, `BoardGeometry.square_at()` |

</details>

## Platform Support

| Platform / session | Capture backend | Overlay behaviour |
|---|---|---|
| **Windows 10 / 11** | `MssCapture` | `WS_EX_LAYERED` + `WS_EX_TRANSPARENT` click-through; `WDA_EXCLUDEFROMCAPTURE` hides it from screenshots |
| **Linux, X11** | `MssCapture` | Overlay briefly hidden during each capture |
| **Linux, Wayland** | `PortalCapture` (XDG Portal + PipeWire + GStreamer via `jeepney`, stored restore token) | Prefers XWayland windows when available; hidden during capture |
| **Any OS (`--mock`)** | `MockCapture` (synthetic checkerboard) | None |
| **Other OSes (incl. macOS)** | Unsupported (`NullCapture`, `supports_capture=False`) | Capture disabled; the app reports an unsupported platform |

## Model, Dataset & Robustness

Model definitions, class order and transforms live in `src/ml/` and are shared between the training notebooks and the live app, so preprocessing cannot drift. `TorchPiecePredictor.from_checkpoint()` loads weights safely (`weights_only=True`), verifies `CLASS_NAMES`, and restores `arch`, `img_size`, `mean` and `std` from the checkpoint.

| Property | Value |
|---|---|
| Checkpoint | `models/best_cnn.pt` — ResNet-18, **11.18M parameters**, **44.8 MB** *(committed to Git)* |
| Input | `128×128` RGB, ImageNet mean/std normalisation |
| Classes (13) | `b_b`, `b_k`, `b_n`, `b_p`, `b_q`, `b_r`, `empty`, `w_B`, `w_K`, `w_N`, `w_P`, `w_Q`, `w_R` |
| Dataset | **7,173** labelled `64×64` RGB squares — **5,154** train / **1,001** val / **1,018** test |
| Integrity checks | Zero MD5 duplicates and zero overlap between splits; `empty` is the smallest class (7.0% of train) |

### Model comparison

Three classifiers were trained in this repository. The app loads **ResNet-18**.

| | **ResNet-18** (app default) | ChessCNN | MobileNetV1 |
|---|---:|---:|---:|
| Input | 128×128 | 64×64 | 64×64 |
| Parameters | 11.18M | 2.19M | 0.16M |
| Checkpoint size | 42.74 MiB | 8.38 MiB | 0.65 MiB |
| Test accuracy (1,018 images) | **100%** | 99.80% | 99.90% |
| Full board, CPU | 317.92 ms | 48.62 ms | 166.64 ms |

Figures come from [`docs/MODEL_COMPARISON.md`](docs/MODEL_COMPARISON.md) (CPU latency: AMD Ryzen 5 5500H, 4 threads; it varies with hardware). Only the ResNet-18 weights are committed; the other two are produced by the notebooks and are not loaded by the app.

> **Honest generalisation note:** a perfect score on this dataset **does not prove live-screen accuracy**, where a calibration box can sit a few pixels off. The ablation below is the honest measure of that risk.

### Shift-robustness ablation (`Notebook/augmentation_ablation.ipynb`)

Three policies were trained for 3 epochs each (seed `42`) and stressed with random pixel shifts on all 1,018 test squares:

| Augmentation policy | Errors at 0 px | Errors at 8 px | Errors at **12 px** |
|---|---|---|---|
| No augmentation (baseline) | **2** / 1,018 | 59 / 1,018 | **265** / 1,018 |
| Rotation ±10° + colour jitter *(used in `model_training.ipynb`)* | 5 / 1,018 | 26 / 1,018 | **53** / 1,018 |
| Shift-aware pipeline (`scripts/training/dataset.py`) | 5 / 1,018 | 6 / 1,018 | **13** / 1,018 |

To retrain or run the notebooks, install `pip install -r requirements-train.txt`.

> *Git tracking note:* `.gitignore` lists `models/*.pt`, which only affects untracked files — `models/best_cnn.pt` is already tracked in Git, so a fresh clone includes the checkpoint out of the box.

## What's Inside

| Path | Contents |
|---|---|
| `main.py`, `src/app.py` | Entry point, Qt bootstrap, logging, XWayland preference |
| `src/ui/` | Control panel, transparent overlay, fullscreen calibrator, `theme.qss` |
| `src/core/` | Backend service, controller, `QThread` worker, 8-step pipeline, shared dataclasses |
| `src/vision/`, `src/ml/`, `src/chess_logic/` | Frame diff → 64 squares → ResNet-18 → FEN & `TurnTracker` → Stockfish |
| `src/utils/platform/` | Windows, X11, Wayland portal and mock capture/overlay backends |
| `Notebook/`, `scripts/training/` | EDA, integrity checks, augmentation ablation, ResNet-18 / ChessCNN / MobileNetV1 training, shared `Dataset` code |
| `models/`, `data/`, `tests/`, `docs/` | `best_cnn.pt`, the 13-class dataset, the test suite (incl. the AST separation test), architecture and model-comparison docs |

<details>
<summary><strong>Full directory tree</strong></summary>

```text
chess/
├── assets/
│   ├── engines/                # Place the Stockfish binary here (gitignored)
│   └── models/                # Optional extra model checkpoints directory
├── config/                    # Runtime JSON settings, calibration & Wayland token (gitignored)
├── data/                      # Labeled 13-class chess-square dataset (train / val / test)
├── docs/
│   ├── ARCHITECTURE.md        # Full architecture, coordinate spaces & module contracts
│   ├── MODEL_COMPARISON.md    # ResNet-18 vs ChessCNN vs MobileNetV1
│   └── media/                 # README banner and screenshots
├── models/
│   └── best_cnn.pt            # Committed default ResNet-18 checkpoint (44.8 MB)
├── Notebook/                  # EDA, ablation, training & evaluation notebooks
├── scripts/
│   └── training/
│       └── dataset.py         # Shared PyTorch datasets & DataLoader builders
├── src/
│   ├── app.py                 # Qt bootstrap, logging, XWayland preference
│   ├── config/                # Settings definitions & atomic JSON persistence
│   ├── core/
│   │   ├── backend.py         # UI-independent backend service
│   │   ├── controller.py      # Thin Frontend <-> Backend composition root
│   │   ├── pipeline.py        # Vision -> ML -> Chess -> Engine pipeline
│   │   ├── types.py           # Shared dataclasses & state enums
│   │   └── worker.py          # Background QThread analysis worker & MockEngine
│   ├── chess_logic/
│   │   ├── board_state_builder.py
│   │   ├── stockfish_engine.py
│   │   └── turn_detection.py
│   ├── ml/
│   │   ├── labels.py
│   │   ├── model.py
│   │   ├── predictor.py
│   │   └── transforms.py
│   ├── ui/
│   │   ├── calibrator.py
│   │   ├── control_panel.py
│   │   ├── frontend.py
│   │   ├── overlay.py
│   │   ├── theme.qss
│   │   └── widgets.py
│   ├── utils/
│   │   ├── logger.py          # Rotating file (2 MB x 3) + console logger
│   │   └── platform/          # Windows, X11, Wayland & mock backends
│   └── vision/
│       ├── board_splitter.py
│       ├── change_detector.py
│       └── geometry.py
├── tests/                     # Automated unit, UI & architecture tests
├── main.py
├── pytest.ini
├── requirements.txt           # Runtime dependencies
├── requirements-dev.txt       # Testing, linting & packaging tools
└── requirements-train.txt     # Training & Jupyter notebook dependencies
```

</details>

## Development

```bash
pip install -r requirements-dev.txt      # pytest, pytest-qt, pyinstaller, ruff
pytest                                   # headless (tests/conftest.py sets QT_QPA_PLATFORM=offscreen)
ruff check src tests                     # lint
python main.py --mock                    # try the UI without a screen, model, or Stockfish
```

**Configuration & logs:** `ConfigStore` writes `config/app_settings.json` and `config/calibration.json` atomically. Defaults: `2 s` capture interval, `400 ms` confirmation delay, `1.5 s` engine time (no depth limit), `MultiPV 3`, overlay opacity `170 / 255`. Rotating logs go to `logs/chess_assistant.log` (2 MB per file, 3 backups).

## Known Limitations

- **Castling rights** are inferred from king and rook home squares — a single frame cannot tell whether a piece moved earlier and returned.
- **En passant** cannot be detected from one static frame.
- **Rapid multi-move sequences** between captures may be ambiguous for `TurnTracker`, which then falls back to **My color**.
- The **entire 8×8 board** must stay unobstructed inside the calibrated area.
- **Misalignment sensitivity:** the committed checkpoint was trained with rotation and colour jitter only, so calibration drift of several pixels reduces accuracy (see the ablation above).
- **Supported OSes:** Windows and Linux (X11 / Wayland) only.

## Built With

[PyTorch](https://pytorch.org/) · [torchvision](https://pytorch.org/vision/) · [OpenCV](https://opencv.org/) · [NumPy](https://numpy.org/) · [PySide6 (Qt 6)](https://doc.qt.io/qtforpython-6/) · [python-chess](https://python-chess.readthedocs.io/) · [Stockfish](https://stockfishchess.org/) · [MSS](https://python-mss.readthedocs.io/) · [Jeepney](https://jeepney.readthedocs.io/)
