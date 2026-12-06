# Chess Assistant

Chess Assistant is a desktop application designed to analyze an on-screen chessboard and display move suggestions through a transparent overlay.

The project combines computer vision, machine learning, chess logic, and a desktop interface. Its intended workflow captures a chessboard, processes its 64 squares, reconstructs the chess position, and sends it to Stockfish for analysis.

Stockfish can return up to three candidate moves, which are displayed visually on the board.

> Chess Assistant is designed as an analysis and visualization tool. It does not click, type, or make moves on chess websites. All moves are made manually by the player. Always follow the fair-play rules of the platform you use.

## Features

- Chessboard screen capture and calibration.
- Board change detection.
- A modular pipeline for processing all 64 squares.
- A 13-class chess-piece classification dataset.
- Stockfish integration for move analysis.
- Visualization of candidate moves through an overlay.
- A desktop control panel.
- Background processing to keep the interface responsive.
- Demo mode for testing the interface without a trained model or real engine.

**Current implementation note:** The application currently uses a mock piece predictor. The real trained classification model has not yet been integrated into the application.

## Installation

### 1. Clone the Repository

```bash
git clone https://github.com/abdo12223/chess.git
cd chess
```

### 2. Create a Virtual Environment

**Windows**

Open PowerShell inside the project directory:

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
```

If PowerShell blocks script execution, activate the environment from Command Prompt:

```cmd
.venv\Scripts\activate.bat
```

**Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install Dependencies

Run the following commands after activating the virtual environment:

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

On Linux, additional system libraries may be required for Qt and screen capture.

An X11 or XWayland session is recommended for more reliable screen capture and overlay behavior.

## Stockfish Setup

Stockfish is an external chess engine and is not included in the repository.

1. Download a suitable build from [stockfishchess.org](https://stockfishchess.org/download/).
2. Place the executable inside `assets/engines/`.

Example filenames:

| Operating System | Executable |
|---|---|
| Windows | `stockfish.exe` |
| Linux | `stockfish-ubuntu-x86-64-avx2` |

On Linux, make the executable runnable:

```bash
chmod +x assets/engines/stockfish-*
```

The application is intended to use a Stockfish executable from the `assets/engines/` directory or from the system `PATH`.

## Running the Application

Activate the virtual environment before starting the application.

**Windows**

```powershell
.venv\Scripts\Activate.ps1
python main.py
```

**Linux**

```bash
source .venv/bin/activate
python main.py
```

For Linux systems running Wayland, you can try launching the application through XWayland:

```bash
QT_QPA_PLATFORM=xcb python main.py
```

### Demo Mode

To launch the interface without a real board capture, trained classifier, or Stockfish engine:

```bash
python main.py --mock
```

Demo mode uses synthetic capture and mock predictions. It is intended for testing the interface and application workflow, not for real chess analysis.

## Usage

1. Launch the application.
2. Select **Calibrate board** or press `Ctrl + R`.
3. Drag a selection around the entire chessboard.
4. Adjust the board orientation if necessary.
5. Press `Enter` to confirm the calibration or `Esc` to cancel.
6. Set the side to move in the control panel.
7. Select **Start** or press `Ctrl + Space` to begin monitoring.

The control panel provides access to the application's analysis and monitoring controls.

When the real classifier is integrated, the processing pipeline will identify the pieces, reconstruct the board position, and prepare it for engine analysis.

### Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `Ctrl + R` | Open board calibration |
| `Ctrl + Space` | Start or stop monitoring |
| `Enter` | Confirm calibration |
| `Esc` | Cancel calibration |
| `F` | Flip board orientation |
| Arrow keys | Adjust selection by 1 pixel |
| `Shift` + Arrow keys | Adjust selection by 10 pixels |

## System Architecture

The application is organized into separate components, each responsible for a specific part of the workflow.

### Processing Pipeline

```text
Screen Capture
      |
      v
Change Detection
      |
      v
Board Extraction
      |
      v
Split into 64 Squares
      |
      v
Piece Classification
      |
      v
Board Reconstruction
      |
      v
FEN Generation and Validation
      |
      v
Stockfish Analysis
      |
      v
Move Visualization
```

This represents the intended processing pipeline. The real piece-classification stage is not yet integrated into the application and currently uses a mock predictor.

### Main Components

| Component | Directory | Responsibility |
|---|---|---|
| Vision | `src/vision/` | Screen capture and image processing |
| Machine Learning | `src/ml/` | Image preprocessing and piece prediction |
| Chess Logic | `src/chess_logic/` | Chess position handling and engine integration |
| Core | `src/core/` | Application coordination |
| User Interface | `src/ui/` | Control panel, calibration, and overlay |

Background processing is handled separately from the graphical interface to help keep the application responsive.

For more information, see [Architecture Documentation](docs/ARCHITECTURE.md).

## Project Structure

```text
chess/
├── assets/
│   └── engines/
├── config/
├── data/
├── docs/
├── Notebook/
├── src/
│   ├── vision/
│   ├── ml/
│   ├── chess_logic/
│   ├── core/
│   └── ui/
├── tests/
├── training/
└── main.py
```

### Directory Overview

| Directory | Description |
|---|---|
| `assets/engines/` | External chess engine executable |
| `config/` | Application settings |
| `data/` | Dataset and image data |
| `docs/` | Project and architecture documentation |
| `Notebook/` | Data analysis and experimentation notebooks |
| `src/vision/` | Screen capture and image processing |
| `src/ml/` | Machine learning components |
| `src/chess_logic/` | Chess position and engine logic |
| `src/core/` | Application coordination |
| `src/ui/` | Graphical interface and overlay |
| `tests/` | Automated tests |
| `training/` | Dataset and model development components |
| `main.py` | Application entry point |

## Dataset

The project includes a dataset of 7,173 labeled chess-square images.

Each image represents an individual square from a chessboard and is resized to 64 × 64 pixels.

The dataset contains 13 classes:

- Six white chess pieces.
- Six black chess pieces.
- One empty-square class.

### Dataset Splits

| Split | Number of Images |
|---|---:|
| Training | 5,154 |
| Validation | 1,001 |
| Testing | 1,018 |
| **Total** | **7,173** |

The dataset is used for developing and evaluating the piece-classification component.

Data exploration and experimentation notebooks are available in the `Notebook/` directory.

**Note:** The dataset is available, but the trained classifier has not yet been integrated into the desktop application.

## Platform Support

Screen capture and overlay behavior depend on the operating system and desktop environment.

| Platform | Screen Capture | Overlay |
|---|---|---|
| Windows 10 / 11 | Supported | Native click-through |
| Linux (X11) | Supported | Platform-dependent behavior |
| Linux (XWayland) | Supported | Depends on compositor |
| Linux (Native Wayland) | Limited | Limited |

For Linux users, X11 or XWayland is recommended.

## Project Status

The project focuses on building a modular chess-analysis desktop application.

The current implementation includes the desktop interface, board calibration workflow, screen-capture components, and chess-engine integration.

The real piece-classification model is still under development and has not yet been integrated into the application. A mock predictor is currently used in its place.

### Planned Work

- Finalize the piece-classification model architecture.
- Complete model training and evaluation.
- Integrate the trained model into the application.
- Improve board reconstruction and position validation.
- Improve side-to-move detection.
- Improve multi-monitor and Wayland compatibility.
- Package the application for Windows and Linux.

### Known Limitations

- Real piece recognition is not yet integrated.
- The side to move must be configured manually.
- Castling rights cannot be reliably determined from a single screenshot because they depend on previous moves.
- En passant availability also depends on the previous move and cannot be determined from a single screenshot.
- Accurate board processing requires the entire chessboard to be visible and correctly calibrated.
- Screen capture and overlay behavior may vary across desktop environments.

## Disclaimer

This project is intended for educational purposes and experimentation with computer vision, machine learning, desktop application development, and chess-engine integration.

Using external engine assistance may violate the fair-play rules of some online chess platforms. Users are responsible for checking and following the rules of the platforms they use.

## Acknowledgements

This project uses the following open-source technologies:

- [PyTorch](https://pytorch.org/)
- [torchvision](https://pytorch.org/vision/)
- [OpenCV](https://opencv.org/)
- [PySide6](https://doc.qt.io/qtforpython-6/)
- [python-chess](https://python-chess.readthedocs.io/)
- [Stockfish](https://stockfishchess.org/)
- [MSS](https://python-mss.readthedocs.io/)