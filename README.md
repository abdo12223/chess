# Chess Assistant

**Real-time on-screen chess analysis powered by Computer Vision, Deep Learning (PyTorch), and Stockfish.**

Chess Assistant is a cross-platform desktop application that watches any 2D chessboard on your screen, classifies all 64 squares with a trained ResNet-18 neural network, reconstructs the live chess position (FEN), evaluates the top 3 candidate moves using Stockfish, and draws them directly over the board through a transparent, click-through overlay.

> **Fair-Play & Educational Notice:** Chess Assistant is built strictly as an educational computer-vision, deep-learning, and chess-analysis visualization tool. It **never** clicks, types, injects scripts, or automates moves. Always follow the fair-play rules of any platform you use.

---

## Why This Project? (The Idea & Problems Solved)

Most chess analysis tools either require manually re-entering positions move by move or rely on fragile browser extensions tied to a single website's DOM structure. **Chess Assistant solves this visually at the OS level:**

| Problem | How Chess Assistant Solves It |
|---|---|
| **Platform lock-in & fragile DOM scraping** | Reads the board directly from pixels using a 13-class **ResNet-18 CNN** (`6 white pieces + 6 black pieces + empty`), working with any 2D chessboard viewer, study board, or video stream. |
| **UI freezes during ML & engine computation** | Runs screen capture, PyTorch inference, and Stockfish MultiPV analysis in a dedicated background `QThread` with change detection and position caching. |
| **Overlay misalignment across monitors & HiDPI scaling** | Separates physical screen pixels, Qt logical pixels, and board-local coordinates via `BoardGeometry` and an interactive drag-to-calibrate tool. |
| **Linux Wayland security restrictions** | Implements a native **XDG Desktop Portal + PipeWire + GStreamer** capture backend alongside `mss` for Windows and X11, plus native Windows `WDA_EXCLUDEFROMCAPTURE` click-through overlays. |
| **Unnecessary engine runs on the opponent's turn** | Includes a legal-move **Turn Tracker** that compares consecutive board states to infer whose turn it is automatically. |

---

## Key Features

- **Interactive Board Calibration (`Ctrl + R`)** – drag a square over any chessboard, flip orientation (`F`), and nudge pixel-by-pixel with arrow keys.
- **Trained ResNet-18 Classifier** – loads `models/best_cnn.pt` by default with its preprocessing metadata (`arch`, `img_size=128`, ImageNet `mean`/`std`, and `classes`).
- **Stockfish Top-3 MultiPV Analysis** – displays ranked moves, SAN notation, centipawn/mate evaluations, search depth, and principal variation tooltips, with automatic engine restart on unexpected termination.
- **Transparent Click-Through Overlay** – draws color-coded arrows, highlights, and rank badges directly on the board with adjustable opacity.
- **Automatic Turn Detection & Caching** – with `auto_turn` enabled, `TurnTracker` compares placements against legal moves using the configured **My color**. The UI shows **Waiting for opponent** when appropriate. Ambiguous changes fall back to the user's turn.
- **Clean Frontend / Backend Separation** – presentation (`src/ui/`) and backend services (`src/core/backend.py`) are strictly decoupled and communicate exclusively through typed signals.
- **Offline Demo Mode (`--mock`)** – test the full UI and workflow without a screen, trained checkpoint, or Stockfish binary.

---

## Architecture Overview

The application enforces a clean separation between **Frontend (Presentation)**, **Backend (Services & State)**, and the **Asynchronous Processing Pipeline**:

```text
                ┌──────────────────────────────────────┐
                │   Frontend Layer (src/ui/)           │
                │   ControlPanel · Overlay · Calibrator│
                └──────────────────┬───────────────────┘
                                   │ Signals / Commands
                        (src/core/controller.py)
                                   │ Signals / Events
                ┌──────────────────▼───────────────────┐
                │   Backend Layer (src/core/backend.py)│
                │   Config · Platform · Model · Engine │
                └──────────────────┬───────────────────┘
                                   │ QThread
                ┌──────────────────▼───────────────────┐
                │   Processing Pipeline (pipeline.py)  │
                │   Capture -> Change Detection        │
                │   -> Split 64 Squares                │
                │   -> ResNet-18 Classification        │
                │   -> FEN Builder & Turn Tracker      │
                │   -> Stockfish Top-3 Analysis        │
                └──────────────────────────────────────┘
```

For full architectural details, coordinate systems, threading guarantees, and module contracts, see **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**.

---

## Getting Started

### Prerequisites

- **Python 3.10+** (64-bit recommended)
- **Git**
- **Stockfish** chess engine binary (see [Stockfish Setup](#stockfish-setup-windows-linux--macos))
- *(Optional)* NVIDIA GPU with CUDA for faster PyTorch inference (CPU works smoothly for 64 squares per move)

### 1. Clone the Repository

```bash
git clone https://github.com/abdo12223/chess.git
cd chess
```

### 2. Installation

#### Windows (10 / 11)

Open **PowerShell** inside the `chess` directory:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

> If PowerShell blocks script activation, run `.\.venv\Scripts\activate.bat` from **Command Prompt (cmd)** instead, or run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once in PowerShell.

#### Linux (Ubuntu / Debian / Fedora)

1. Create and activate the virtual environment:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

2. Install system packages if you are running **Native Wayland** (required for XDG Desktop Portal + PipeWire screen capture):

   - **Ubuntu / Debian:**
     ```bash
     sudo apt update
     sudo apt install xdg-desktop-portal xdg-desktop-portal-gnome pipewire gstreamer1.0-plugins-base gstreamer1.0-pipewire gstreamer1.0-tools
     ```
   - **Fedora:**
     ```bash
     sudo dnf install xdg-desktop-portal xdg-desktop-portal-gnome pipewire gstreamer1-plugins-base pipewire-gstreamer gstreamer1-plugins-good
     ```

   > On **X11**, capture uses `mss`. On **Wayland**, capture uses the desktop portal and PipeWire when available. A restore token can be reused when supported by the desktop.

   On Linux, `src/app.py` prefers XWayland (`xcb`) on Wayland sessions when the probe succeeds. It clears OpenCV's `cv2` Qt plugin path before creating the application. For X11 troubleshooting, check `DISPLAY` and the Qt platform setting. `QT_QPA_PLATFORM=xcb python main.py` explicitly selects X11/XWayland when available.

---

## Stockfish Setup (Windows, Linux & macOS)

Stockfish binaries are large platform-specific executables and are **not** committed to Git. Download the build matching your CPU and OS:

- **Official Download Page (Recommended):** https://stockfishchess.org/download/
- **All GitHub Releases:** https://github.com/official-stockfish/Stockfish/releases

### Option A: Place the Binary in `assets/engines/` (Recommended)

Extract the downloaded archive and place the executable inside `assets/engines/`:

| Operating System | Expected Path Example | Post-Download Step |
|---|---|---|
| **Windows** | `assets/engines/stockfish.exe` (or `stockfish-windows-x86-64-avx2.exe`) | Ready to use |
| **Linux** | `assets/engines/stockfish-ubuntu-x86-64-avx2` (or `stockfish`) | `chmod +x assets/engines/stockfish*` |
| **macOS** | `assets/engines/stockfish` | `chmod +x assets/engines/stockfish*` |

### Option B: Install Stockfish on Your System `PATH`

Chess Assistant automatically checks `PATH` if no binary is found in `assets/engines/`:

- **Ubuntu / Debian:** `sudo apt install stockfish`
- **Fedora:** `sudo dnf install stockfish`
- **macOS (Homebrew):** `brew install stockfish`

---

## Running the Application

Activate your virtual environment, then run:

**Windows (PowerShell):**
```powershell
.\.venv\Scripts\Activate.ps1
python main.py
```

**Linux:**
```bash
source .venv/bin/activate
python main.py
```

### Demo Mode (No Board, Model, or Stockfish Required)

```bash
python main.py --mock
```

Demo mode uses a synthetic checkerboard, mock piece predictions, and a mock legal-move engine so you can explore or test the interface anywhere.

---

## Usage & Keyboard Shortcuts

1. Launch `python main.py`.
2. Click **Calibrate board** (or press `Ctrl + R`).
3. Drag a selection around the 8×8 chessboard, press `F` to flip orientation if playing Black, and use arrow keys to fine-tune.
4. Press `Enter` to confirm (`Esc` to cancel).
5. Choose **My color** (`White` / `Black`) in the control panel.
6. Click **Start** (or press `Ctrl + Space`) to begin live monitoring.

| Shortcut | Action |
|---|---|
| `Ctrl + R` | Open board calibration |
| `Ctrl + Space` | Start / stop live monitoring |
| `Enter` | Confirm calibration selection |
| `Esc` | Cancel calibration |
| `F` | Flip board orientation (White / Black at bottom) |
| `Arrow keys` | Nudge calibration box by 1 px |
| `Shift + Arrow keys` | Nudge calibration box by 10 px |

---

## Project Structure

```text
chess/
├── assets/
│   ├── engines/                # Place Stockfish executable here (gitignored)
│   └── models/                 # Optional model checkpoints directory
├── config/                     # Runtime JSON settings & calibration (gitignored)
├── data/                       # Labeled 13-class chess-square dataset (train/val/test)
├── docs/
│   └── ARCHITECTURE.md         # Detailed system architecture & contracts
├── models/                     # Default trained checkpoint (best_cnn.pt, gitignored)
├── Notebook/                   # EDA, ablation, training & evaluation notebooks
├── scripts/
│   └── training/
│       └── dataset.py          # Shared PyTorch datasets & DataLoader builders
├── src/
│   ├── app.py                  # Qt bootstrap, logging, XWayland preference
│   ├── config/                 # Settings definitions and JSON persistence
│   ├── core/
│   │   ├── backend.py          # UI-independent backend service
│   │   ├── controller.py       # Thin Frontend <-> Backend composition root
│   │   ├── pipeline.py         # Vision -> ML -> Chess -> Engine pipeline
│   │   ├── types.py            # Shared dataclasses & state enums
│   │   └── worker.py           # Background QThread analysis worker & MockEngine
│   ├── chess_logic/
│   │   ├── board_state_builder.py  # 64 predictions -> validated chess.Board / FEN
│   │   ├── stockfish_engine.py     # MultiPV UCI wrapper with auto-restart
│   │   └── turn_detection.py       # Legal-move side-to-move inference
│   ├── ml/
│   │   ├── labels.py           # Canonical 13-class names
│   │   ├── model.py            # ResNet-18 classifier definition
│   │   ├── predictor.py        # TorchPiecePredictor & MockPiecePredictor
│   │   └── transforms.py       # Shared training/inference preprocessing
│   ├── ui/                     # Pure Frontend layer (PySide6)
│   │   ├── calibrator.py       # Fullscreen drag-to-select calibrator
│   │   ├── control_panel.py    # Desktop control panel window
│   │   ├── frontend.py         # Frontend UI coordinator
│   │   ├── overlay.py          # Transparent click-through suggestion overlay
│   │   ├── theme.qss           # Dark theme stylesheet
│   │   └── widgets.py          # StatusDot, MoveRow & score formatting
│   ├── utils/
│   │   ├── logger.py           # Rotating file + console logger
│   │   └── platform/           # Windows, X11, and Wayland capture/overlay backends
│   └── vision/
│       ├── board_splitter.py   # Splits board image into 64 squares
│       ├── change_detector.py  # Frame-diff detector
│       └── geometry.py         # Coordinate conversion & BoardGeometry
├── tests/                      # Automated unit, UI & architecture tests
├── main.py                     # Application entry point
├── pytest.ini
├── requirements.txt            # Runtime dependencies
├── requirements-dev.txt        # Testing, linting & packaging tools
└── requirements-train.txt      # Training & Jupyter notebook dependencies
```

---

## Machine Learning & Dataset

The piece classifier is trained on **7,173 labeled chess-square images** across **13 classes** (6 white pieces, 6 black pieces, and `empty`):

| Split | Images |
|---|---:|
| Training | 5,154 |
| Validation | 1,001 |
| Testing | 1,018 |
| **Total** | **7,173** |

- **Default model:** **ResNet-18** (`models/best_cnn.pt`) uses 128×128 ImageNet-normalized RGB inputs. `Notebook/model_training.ipynb` records **100% test accuracy** on the 1,018-image test split. Live-screen accuracy has not been established by that result.
- **Scratch experiment:** `Notebook/train_scrath.ipynb` trains a custom `ChessCNN` at 64×64 and records 98.13% test accuracy. Its `chess_cnn_scratch.pt` architecture is not supported by the default application loader.
- **Model comparison:** See **[docs/MODEL_COMPARISON.md](docs/MODEL_COMPARISON.md)** for the side-by-side comparison of MobileNetV1, ChessCNN, and ResNet-18 (accuracy metrics, parameters, MACs/FLOPs, checkpoint size, and CPU latency).
- **Experiments & Analysis:** Full EDA, data-integrity verification, class-imbalance handling, augmentation ablation, and training notebooks are available in `Notebook/`.
- **Training Dependencies:** To run the notebooks or retrain models, install:
  ```bash
  pip install -r requirements-train.txt
  ```

---

## Development & Testing

Install development dependencies and run the full test suite (runs headlessly via `QT_QPA_PLATFORM=offscreen`):

```bash
pip install -r requirements-dev.txt
pytest
```

Optional linting with Ruff:

```bash
ruff check src tests
```

---

## Known Limitations

- **Castling rights** are inferred from king and rook home squares (a single screenshot cannot know if a piece previously moved and returned).
- **En passant** availability cannot be determined from a single static frame.
- **Rapid multi-move sequences** between capture intervals may trigger a fallback to the configured player's turn in `TurnTracker`.
- Accurate classification requires the entire 8×8 board to remain unobstructed inside the calibrated area.

---

## Built With

- [PyTorch](https://pytorch.org/) & [torchvision](https://pytorch.org/vision/) — ResNet-18 piece classification
- [OpenCV](https://opencv.org/) & [NumPy](https://numpy.org/) — frame processing & change detection
- [PySide6 (Qt 6)](https://doc.qt.io/qtforpython-6/) — desktop UI, calibration & transparent overlay
- [python-chess](https://python-chess.readthedocs.io/) & [Stockfish](https://stockfishchess.org/) — chess rules, FEN validation & engine analysis
- [MSS](https://python-mss.readthedocs.io/) & [Jeepney](https://jeepney.readthedocs.io/) — cross-platform X11/Windows & Wayland portal screen capture
