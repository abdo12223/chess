"""AppController: connects the Frontend (UI) to the Backend (Logic).

Read this file first to understand how the whole app fits together:
  - Frontend (src/ui/frontend.py)  -> draws windows and captures user clicks
  - Backend  (src/core/backend.py) -> captures screen, runs AI + Stockfish
"""

from __future__ import annotations

from PySide6.QtCore import QObject

from src.config.store import AppSettings, ConfigStore
from src.core.backend import (
    ChessAssistantBackend,
    make_predictor_factory,
    resolve_model_checkpoint,
)
from src.ui.frontend import ChessAssistantFrontend

__all__ = [
    "AppController",
    "ChessAssistantBackend",
    "ChessAssistantFrontend",
    "make_predictor_factory",
    "resolve_model_checkpoint",
]


class AppController(QObject):
    """Connects user actions in the Frontend to commands in the Backend."""

    def __init__(
        self,
        store: ConfigStore,
        *,
        force_mock: bool = False,
        qt_platform: str | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.backend = ChessAssistantBackend(
            store, force_mock=force_mock, qt_platform=qt_platform, parent=self
        )
        self.frontend = ChessAssistantFrontend(
            self.backend.platform.overlay_backend, parent=self
        )
        self._connect()

    def _connect(self) -> None:
        panel = self.frontend.panel
        fe = self.frontend
        be = self.backend

        # 1. User clicks in UI -> Backend commands
        panel.calibrate_requested.connect(self._open_calibration)
        panel.start_requested.connect(be.start_watching)
        panel.stop_requested.connect(be.stop_watching)
        panel.analyse_now_requested.connect(be.analyse_now)
        panel.side_changed.connect(be.set_side)
        panel.orientation_changed.connect(be.set_orientation)
        panel.opacity_changed.connect(be.set_opacity)
        panel.show_all_changed.connect(be.set_show_all)
        panel.always_on_top_changed.connect(be.set_always_on_top)
        panel.mock_changed.connect(be.set_mock_mode)
        panel.closing.connect(be.shutdown)

        fe.calibration_accepted.connect(be.accept_calibration)
        fe.calibration_cancelled.connect(be.cancel_calibration)

        # 2. Backend events -> UI updates
        be.state_changed.connect(fe.set_state)
        be.observation_ready.connect(fe.show_observation)
        be.analysis_ready.connect(fe.show_analysis)
        be.calibration_changed.connect(fe.apply_calibration)
        be.watching_changed.connect(fe.set_watching)
        be.settings_changed.connect(self._sync_settings)
        be.info_changed.connect(fe.set_info)
        be.mock_availability_changed.connect(fe.set_mock_available)
        be.capture_starting.connect(fe.overlay.hide_for_capture)
        be.capture_finished.connect(fe.overlay.show_after_capture)
        be.notice_requested.connect(fe.show_notice)
        be.error_occurred.connect(fe.show_error)
        be.shutdown_done.connect(fe.close_and_quit)

    def _open_calibration(self) -> None:
        monitors = self.backend.prepare_calibration()
        self.frontend.open_calibration(
            monitors,
            orientation=self.backend.settings.orientation,
            calibration_builder=self.backend.build_calibration,
        )

    def _sync_settings(self, settings: AppSettings) -> None:
        self.frontend.apply_settings(settings, effective_mock=self.backend.effective_mock())

    def start(self) -> None:
        self.backend.initialize()
        self.frontend.show()

    def shutdown(self) -> None:
        self.backend.shutdown()
