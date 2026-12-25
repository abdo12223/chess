# System Architecture

Chess Assistant is a cross-platform Qt 6 (`PySide6`) desktop application built around a strict **Frontend / Backend separation** and an asynchronous **Vision -> ML -> Chess Logic -> Engine** processing pipeline.

The design prioritizes three engineering goals:

1. **Strict layer isolation** – UI widgets never touch PyTorch, Stockfish, worker threads, or JSON storage; backend services never import `QtWidgets` or `QtGui`.
2. **Non-blocking responsiveness** – screen capture, CNN inference, and Stockfish search run on a dedicated `QThread` so the desktop UI stays responsive at all times.
3. **Training–inference parity** – the model definition, class ordering, and image preprocessing live in shared modules (`src/ml/`) and are verified against checkpoint metadata at load time.

---

## 1. High-Level Layered Architecture

```text
+-----------------------------------------------------------------------------+
|                        ENTRY POINT (main.py / src/app.py)                   |
|        Logging setup · XWayland preference · QApplication · Theme QSS       |
+--------------------------------------+--------------------------------------+
                                       |
                                       v
+-----------------------------------------------------------------------------+
|                  COMPOSITION ROOT (src/core/controller.py)                  |
|            Wires Frontend user intents <-> Backend state signals            |
+-------------------+-------------------------------------+-------------------+
                    |                                     |
        User Intents (Signals)                 State Updates (Signals)
                    |                                     |
                    v                                     v
+---------------------------------------+  +----------------------------------+
|         FRONTEND (src/ui/)            |  |      BACKEND (src/core/)         |
|  - ChessAssistantFrontend             |  |  - ChessAssistantBackend         |
|  - ControlPanel & Widgets             |  |  - ConfigStore (JSON settings)   |
|  - OverlayWindow (transparent HUD)    |  |  - Platform factory              |
|  - CalibrationWindow (drag selector)  |  |  - Checkpoint & engine resolvers |
|  - theme.qss (dark Qt stylesheet)     |  |  - QThread lifecycle manager     |
+---------------------------------------+  +----------------+-----------------+
                                                            |
                                                 Qt Signals | (Cross-thread)
                                                            v
                                           +----------------------------------+
                                           |   WORKER THREAD (worker.py)      |
                                           |   AnalysisWorker + QTimer        |
                                           +----------------+-----------------+
                                                            |
                                                            v
                                           +----------------------------------+
                                           |  PROCESSING PIPELINE             |
                                           |  (src/core/pipeline.py)          |
                                           |  1. Capture (utils/platform/)    |
                                           |  2. ChangeDetector (vision/)     |
                                           |  3. BoardSplitter (vision/)      |
                                           |  4. TorchPiecePredictor (ml/)    |
                                           |  5. BoardStateBuilder (chess)    |
                                           |  6. TurnTracker (chess_logic/)   |
                                           |  7. StockfishEngine (chess)      |
                                           +----------------------------------+
```

---

## 2. Frontend / Backend Separation

The architectural boundary between `src/ui/` (Frontend) and `src/core/backend.py` (Backend) is enforced by automated AST checks in `tests/test_architecture_separation.py`:

| Layer | Location | Owns | Forbidden Dependencies |
|---|---|---|---|
| **Frontend** | `src/ui/` | `ChessAssistantFrontend`, `ControlPanel`, `OverlayWindow`, `CalibrationWindow`, `widgets.py`, `theme.qss` | `torch`, `torchvision`, `chess.engine`, `src.ml`, `src.chess_logic`, `src.core.backend`, `src.core.worker`, `src.core.pipeline` |
| **Backend** | `src/core/backend.py` | `ChessAssistantBackend`, settings & calibration persistence, platform selection, model/engine factories, `QThread` + `AnalysisWorker` lifecycle | `PySide6.QtWidgets`, `PySide6.QtGui`, `src.ui` |
| **Composition Root** | `src/core/controller.py` | `AppController` – instantiates Backend and Frontend and connects their signals | Contains no business logic or painting code |

### Communication Contract

- **Frontend -> Backend (User Intents):**
  - `calibrate_requested`, `calibration_accepted(BoardCalibration)`, `calibration_cancelled`
  - `start_requested`, `stop_requested`, `analyse_now_requested`
  - `side_changed(str)`, `orientation_changed(str)`, `opacity_changed(int)`, `show_all_changed(bool)`, `always_on_top_changed(bool)`, `mock_changed(bool)`, `closing`
- **Backend -> Frontend (State Events):**
  - `state_changed(state, message)`
  - `observation_ready(BoardObservation)`
  - `analysis_ready(AnalysisResult)`
  - `calibration_changed(BoardGeometry | None, preview)`
  - `watching_changed(bool)`
  - `settings_changed(AppSettings)`
  - `info_changed(model_label, engine_label)`
  - `mock_availability_changed(available, reason)`
  - `capture_starting` / `capture_finished`
  - `notice_requested(title, message)`, `error_occurred(message)`, `shutdown_done`

---

## 3. End-to-End Processing Pipeline

Each monitoring cycle runs inside `AnalysisWorker` on the worker thread:

```text
Single-shot QTimer tick
        │
        ▼
CaptureBackend.capture(physical_rect)        ──►  (H, W, 3) BGR board frame
        │
        ▼
ChangeDetector.detect_change(frame)          ──►  ignores tiny noise (< 0.4% pixels);
        │                                         schedules confirmation tick on change
        ▼  (stable frame)
BoardSplitter.split(frame)                   ──►  64 × (h, w, 3) BGR squares
        │
        ▼
TorchPiecePredictor.predict(squares)         ──►  64 × SquarePrediction (ResNet-18)
        │
        ▼
BoardStateBuilder.build_board(...)           ──►  chess.Board + FEN validation
        │
        ▼
TurnTracker.update(fen)                      ──►  inferred side-to-move (when auto_turn=True)
        │
        ▼
Position Cache lookup                        ──►  keyed by (board_fen, turn, castling)
        │  (cache miss & my turn or forced)
        ▼
StockfishEngine.analyse_top_moves(multipv=3) ──►  MoveSuggestion[1..3] (auto-restarts on crash)
        │
        ▼
AnalysisResult signal                        ──►  ChessAssistantFrontend (ControlPanel + OverlayWindow)
```

---

## 4. Coordinate Systems & HiDPI Handling

Mixing coordinate spaces causes misaligned overlays on scaled displays. The application separates three explicit spaces managed by `src/vision/geometry.py`:

| Coordinate Space | Units | Used By |
|---|---|---|
| **Physical pixels** | Native display pixels | `MssCapture`, `PortalCapture`, `BoardCalibration.physical_rect` |
| **Qt logical pixels** | Device-independent pixels (DIP) | `CalibrationWindow`, `OverlayWindow` geometry, `BoardCalibration.logical_rect` |
| **Board-local pixels** | `0 .. board_size` relative to board top-left | `BoardGeometry.square_rect()`, `BoardGeometry.square_at()` |

- `BoardCalibration` persists both logical and physical rectangles alongside `screen_name`, `dpr`, and `orientation`.
- `CalibrationWindow` enforces a square selection (shorter drag side wins) and delegates conversion to `ChessAssistantBackend.build_calibration()`.
- `OverlayWindow` spans the target screen and translates board-local coordinates by `logical_rect.topLeft() - window_origin`, ensuring accurate alignment on both X11/Windows and Wayland compositors.

---

## 5. Threading & Concurrency Model

- **Main UI Thread:** runs `QApplication`, `ChessAssistantFrontend` (`ControlPanel`, `OverlayWindow`, `CalibrationWindow`), `ChessAssistantBackend`, and `AppController`.
- **Worker Thread (`QThread`):** owns `AnalysisWorker`, the single-shot `QTimer`, the active `CaptureBackend`, `PiecePredictor`, and `StockfishEngine`.
- **Generation check:** `AnalysisWorker.force()` and `stop()` increment `_generation`. `_analyse()` checks it before emitting results. These slots run on the worker event loop, so queued requests may wait for synchronous analysis to finish.
- **Clean shutdown:** `worker.finished` connects to `QThread.quit` via `Qt.ConnectionType.DirectConnection` so the worker event loop exits promptly while the main thread waits in `stop_watching()`.

---

## 6. Machine Learning & Preprocessing Parity

All ML inference contracts live under `src/ml/`:

- `src/ml/labels.py` – canonical 13-class ordering (`b_b`, `b_k`, `b_n`, `b_p`, `b_q`, `b_r`, `empty`, `w_B`, `w_K`, `w_N`, `w_P`, `w_Q`, `w_R`).
- `src/ml/model.py` – `build_chess_resnet18()` shared between training and live inference.
- `src/ml/transforms.py` – `get_train_transforms()`, `get_eval_transforms()`, and `preprocess_squares()` (handles OpenCV `BGR -> RGB` conversion and batch stacking).
- `src/ml/predictor.py` – `TorchPiecePredictor.from_checkpoint()` loads weights safely with `weights_only=True`, verifies exact `CLASS_NAMES` ordering, and restores preprocessing metadata (`arch`, `img_size`, `mean`, `std`) directly from the checkpoint (`models/best_cnn.pt` uses 128×128 ImageNet-normalized inputs).

`src/core/backend.py::resolve_model_checkpoint()` checks the configured `model_path` first, then `assets/models/best_cnn.pt` and `models/best_cnn.pt`. With no default file it returns `None`, allowing the mock predictor factory. A configured path is returned even if missing.

`Notebook/train_scrath.ipynb` is an experimental 64×64 custom `ChessCNN` study. Its `chess_cnn_scratch` checkpoint is not supported by the current loader. `Notebook/model_training.ipynb` records 100% test accuracy for ResNet-18, which does not measure live-screen accuracy. `scripts/training/dataset.py` provides shared dataset and loader builders; the augmentation comparison is in `Notebook/augmentation_ablation.ipynb`.

---

## 7. Chess Logic & Engine Integration

- **`BoardStateBuilder` (`src/chess_logic/board_state_builder.py`):** maps the 64 screen-order predictions into a `chess.Board` respecting orientation (`white` or `black` at bottom), infers best-effort castling rights from king/rook home squares, and validates legality via `board.is_valid()` with human-readable error descriptions.
- **`TurnTracker` (`src/chess_logic/turn_detection.py`):** compares consecutive piece placements against legal moves to infer whether the user or the opponent just moved, avoiding redundant Stockfish queries while waiting for the opponent.
- **`StockfishEngine` (`src/chess_logic/stockfish_engine.py`):** locates Stockfish in `assets/engines/` or on `PATH`, runs UCI `analyse(..., multipv=3)`, formats SAN/UCI/centipawn/mate scores, and automatically restarts the Stockfish process if it terminates unexpectedly.

---

## 8. Cross-Platform Layer (`src/utils/platform/`)

`create_platform()` selects the appropriate capture and overlay backends at startup:

On Linux, `src/app.py::run()` clears a `cv2` Qt plugin path and calls `_prefer_xwayland()` before creating `QApplication`. Qt imports occur at module import time. The preference respects an explicit `QT_QPA_PLATFORM` and selects `xcb` only after a successful probe. `session_is_wayland()` also checks desktop session variables, so an `xcb` window on a Wayland desktop can still use portal capture.

| Platform / Session | Capture Backend | Overlay Strategy |
|---|---|---|
| **Windows 10 / 11** | `MssCapture` (`mss`) | `WindowsOverlayBackend`: native click-through (`WS_EX_LAYERED \| WS_EX_TRANSPARENT`) + `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)` |
| **Linux (X11)** | `MssCapture` (`mss`) | `X11OverlayBackend`: briefly hides overlay around capture |
| **Linux (Wayland)** | `PortalCapture` (XDG Desktop Portal + PipeWire + GStreamer, with persistent `restore_token`) | Prefers XWayland (`xcb`) for reliable window positioning & stacking (`_prefer_xwayland()`), hides overlay during capture |
| **Demo Mode (`--mock`)** | `MockCapture` (synthetic checkerboard) | `NoopOverlayBackend` + `MockPiecePredictor` + `MockEngine` |

---

## 9. Module Reference

| Path | Responsibility |
|---|---|
| `main.py` | Application entry point |
| `src/app.py` | Qt bootstrap, logging initialization, XWayland preference, stylesheet loader |
| `src/config/settings.py` | Canonical project paths (`data/`, `assets/`, `config/`, `logs/`) |
| `src/config/store.py` | Dataclasses (`AppSettings`, `BoardCalibration`) and atomic JSON persistence (`ConfigStore`) |
| `src/core/types.py` | Shared DTOs (`AppState`, `SquarePrediction`, `BoardObservation`, `MoveSuggestion`, `AnalysisResult`, `AnalysisContext`, `PipelineResult`) |
| `src/core/backend.py` | UI-free backend coordinator (`ChessAssistantBackend`) and checkpoint resolver |
| `src/core/controller.py` | Composition root (`AppController`) wiring Frontend and Backend |
| `src/core/worker.py` | Background `AnalysisWorker` (`QThread`) and `MockEngine` |
| `src/core/pipeline.py` | UI-agnostic `AnalysisPipeline` (`split -> predict -> FEN -> turn -> engine`) |
| `src/ui/frontend.py` | Presentation coordinator (`ChessAssistantFrontend`) |
| `src/ui/control_panel.py` | Main desktop control panel window |
| `src/ui/overlay.py` | Transparent click-through suggestion overlay |
| `src/ui/calibrator.py` | Fullscreen drag-to-select calibration window |
| `src/ui/widgets.py` | Reusable UI widgets (`StatusDot`, `MoveRow`) and `format_score` helper |
| `src/ui/theme.qss` | Dark Qt stylesheet |
| `src/vision/board_splitter.py` | Splits a board frame into 64 reading-order squares with configurable inset |
| `src/vision/change_detector.py` | Frame-diff detector with resolution-aware pixel threshold |
| `src/vision/geometry.py` | Screen/monitor matching and `BoardGeometry` square mapping |
| `src/ml/` | Labels, ResNet-18 builder, shared transforms, and checkpoint predictor |
| `src/chess_logic/` | `BoardStateBuilder`, `TurnTracker`, and `StockfishEngine` |
| `src/utils/` | Rotating file logger and platform capture/overlay backends |
| `scripts/training/dataset.py` | Shared PyTorch `ImageFolder` datasets and `DataLoader` builders |

---

## 10. Automated Testing

All automated tests live in `tests/` and run headlessly via `QT_QPA_PLATFORM=offscreen` (configured in `tests/conftest.py`):

- `test_architecture_separation.py` – AST boundary checks enforcing Frontend/Backend isolation + score formatting tests
- `test_geometry.py` – square coordinate mapping, HiDPI conversion, monitor matching
- `test_board_splitter.py` – 64-square reading order, inset cropping, input validation
- `test_board_state_builder.py` – FEN generation, board orientation, castling/clocks, invalid positions
- `test_turn_detection.py` – legal-move turn inference and ambiguity fallback
- `test_pipeline.py` – end-to-end pipeline execution and engine cache behavior
- `test_predictor.py` & `test_predictor_integration.py` – mock predictor, ResNet-18 checkpoint loading, metadata parity, and model path resolution
- `test_engine.py` – Stockfish binary discovery, MultiPV parsing, and `MockEngine`
- `test_portal_capture.py` – Wayland portal stream parsing and error handling
- `test_config_store.py` – atomic JSON round-trips and corrupted-file fallback
- `test_transforms_dataloaders.py` – shared dataset splits and transform pipeline checks
- `test_ui.py` – `ControlPanel`, `OverlayWindow`, and `CalibrationWindow` rendering and signal tests
