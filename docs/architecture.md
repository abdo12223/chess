# Architecture

This document describes how I plan to connect the parts of Chess Assistant. The source files are currently a scaffold, so the flow below is the intended design rather than a description of a finished implementation.

## Main flow

```mermaid
flowchart TD
    A["Chessboard on screen"] --> B["Screen capture"]
    B --> C["Board detection"]
    C --> D["Piece recognition"]
    D --> E["Build board state"]
    E --> F["Validate position / create FEN"]
    F --> G["Stockfish"]
    G --> H["Suggested move"]
    H --> I["Tkinter overlay"]
    I --> J["Player makes the move"]
    
    K["Training scripts"] -. "model weights" .-> D
    L["Config"] -. "settings" .-> B
    L -.-> D
    L -.-> G
    L -.-> I
```

## What each part is responsible for

| Part | Responsibility |
|---|---|
| `vision/` | Capture the screen, find the board, and detect when its position changes. |
| `ml/` | Load the trained model and classify the pieces on the board. |
| `chess_logic/` | Keep track of the position, build FEN, and communicate with the chess engine. |
| `core/` | Coordinate the steps and run longer tasks without blocking the interface. |
| `ui/` | Let the user calibrate the board, control the app, and see the suggested move. |
| `utils/` | Shared helpers such as logging and Windows-specific functions. |
| `training/` | Prepare data, train the model, and evaluate it. |
| `config/` | Store application settings. |

## A few things to get right

- A piece prediction is not automatically a valid chess position. The board state should be checked before it is sent to Stockfish.
- FEN contains more than the locations of the pieces. Side to move, castling rights, and en-passant state may need information from previous moves.
- Stockfish should have a time or depth limit so analysis does not hold up the rest of the app.
- The Tkinter event loop should stay responsive. Capture and analysis work should not run as long blocking tasks on the UI thread.
- If the model is unsure about a square, the app should handle that case instead of quietly sending a possibly wrong position to the engine.

## Current status

The folders and filenames are in place, but the tracked Python files are still empty placeholders at this point. The diagram is a plan for implementation; it should be updated when the actual pipeline is working.
