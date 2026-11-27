# Source code layout

The project is split by responsibility so that screen capture, recognition, chess rules, engine analysis, and the interface do not end up in one large file.

## Current layout

```text
src/
├── chess_logic/
│   ├── engine.py
│   ├── fen_builder.py
│   └── state_manager.py
├── core/
│   ├── pipeline.py
│   └── worker.py
├── ml/
│   ├── model.py
│   ├── predictor.py
│   └── transforms.py
├── ui/
│   ├── calibrator.py
│   ├── control_panel.py
│   └── overlay.py
├── utils/
│   ├── logger.py
│   └── win32_helpers.py
└── vision/
    ├── board_detector.py
    ├── change_detector.py
    └── screen_capture.py
```

## Responsibilities

### `vision/`
Anything related to getting a usable board image from the screen goes here.

- `screen_capture.py`: capture the selected screen area.
- `board_detector.py`: locate the board and work out its square boundaries.
- `change_detector.py`: notice when the board has changed so the app does not needlessly process every frame.

### `ml/`
Model code stays separate from image capture.

- `model.py`: define the PyTorch model.
- `transforms.py`: prepare square images in the format expected by the model.
- `predictor.py`: load weights and run predictions.

### `chess_logic/`
This part turns recognition output into something the chess engine can understand.

- `state_manager.py`: maintain the current board state.
- `fen_builder.py`: build a FEN string from the available game state.
- `engine.py`: handle Stockfish analysis and return the suggested move.

### `core/`
The application flow belongs here.

- `pipeline.py`: connect capture, recognition, board state, and analysis.
- `worker.py`: run work that should not block the interface.

### `ui/`
User-facing desktop controls live here.

- `calibrator.py`: help the user select or adjust the board area.
- `control_panel.py`: application controls and status.
- `overlay.py`: display the suggested move over the screen.

### `utils/`
Small shared helpers that do not belong to one specific feature.

- `logger.py`: application logging.
- `win32_helpers.py`: Windows-specific helpers.

## Other folders

- `config/`: application settings.
- `assets/models/`: local model weights. Model files are ignored by Git.
- `assets/engines/`: local Stockfish executable. Engine binaries are ignored by Git.
- `tests/`: tests for chess logic, vision, and engine integration.
- `training/`: dataset handling, training, and evaluation scripts.

## A note before adding code

The files in the current scaffold are empty. Keep these responsibilities as a guide, but only add classes and functions when there is actual code for them. If a module starts doing too many unrelated things, split it then rather than creating folders just to make the tree look bigger.
