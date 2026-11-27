# Chess Assistant

A desktop chess assistant for Windows. The idea is to read a chess position from the screen, analyse it with Stockfish, and show the suggested move in a small overlay.

The project is at an early stage. The repository currently contains the initial folder structure; the full screen-to-move workflow is still being built.

## What I'm working towards

- Capture the part of the screen where the chessboard is displayed.
- Find the board and identify the pieces.
- Convert the detected position into FEN.
- Send the position to Stockfish for analysis.
- Show the suggested move in a transparent Tkinter overlay.

The player makes the move manually. The application is intended to provide a suggestion, not interact with the chess website or play on the user's behalf.

## How it should work

```mermaid
flowchart TD
    A[Screen capture] --> B[Board detection]
    B --> C[Piece recognition]
    C --> D[Build chess position]
    D --> E[Validate position and create FEN]
    E --> F[Stockfish analysis]
    F --> G[Show suggested move]
    G --> H[Tkinter overlay]
```

More detail is available in [the architecture notes](docs/architecture.md).

## Tools and libraries

| Tool | Purpose |
|---|---|
| Python | Main language |
| OpenCV | Image processing and board detection |
| PyTorch / TorchVision | Piece recognition model |
| MSS | Screen capture |
| python-chess | Chess positions, FEN, and UCI communication |
| Stockfish | Position analysis |
| Tkinter | Desktop interface and move overlay |
| NumPy / Pillow | Image and array handling |

Stockfish is a separate program; installing the Python requirements does not install the Stockfish executable.

## Project layout

```text
.
├── assets/          # Model files and engine binaries (kept out of Git)
├── config/          # Application settings
├── docs/            # Project and architecture notes
├── src/
│   ├── chess_logic/ # Board state, FEN, and engine-related chess logic
│   ├── core/        # Main processing flow and background worker
│   ├── ml/          # Model, prediction, and image transforms
│   ├── ui/          # Calibration, control panel, and overlay
│   ├── utils/       # Logging and Windows helpers
│   └── vision/      # Screen capture and board detection
├── tests/           # Tests
├── training/        # Dataset, training, and evaluation scripts
├── main.py          # Application entry point
└── requirements.txt
```

See [the source layout notes](docs/project-structure.md) before adding new modules.

## Setup

The current project scaffold is intended for Windows.

```powershell
git clone https://github.com/abdo12223/chess.git
cd chess

python -m venv .venv
.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
pip install -r requirements.txt
```

You will also need to download Stockfish separately and point the application configuration to its executable when that part is implemented.

## Running

There isn't a working application command yet. The entry point and the full pipeline still need implementation. I'll add the exact run instructions once the first end-to-end version is ready.

## Development notes

- Keep screen capture, image processing, chess logic, engine communication, and UI code separate.
- Keep model training code under `training/`; runtime inference belongs under `src/ml/`.
- Don't commit local model weights, Stockfish executables, calibration files, or virtual environments.
- Add tests as each part of the pipeline becomes usable.

## Status

This is a work in progress, not a finished release. The next milestones are board detection, piece recognition, FEN generation, Stockfish integration, and the overlay.

## License

A license has not been added yet. Until one is chosen and included in the repository, the project should be treated as all rights reserved.
