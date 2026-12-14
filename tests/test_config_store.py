import json

from src.config.store import AppSettings, BoardCalibration, ConfigStore


def test_settings_round_trip(tmp_path):
    store = ConfigStore(tmp_path)
    settings = AppSettings(
        capture_interval_ms=1500,
        overlay_opacity=200,
        side_to_move="black",
        use_mock_capture=True,
    )
    store.save_settings(settings)

    loaded = store.load_settings()
    assert loaded.capture_interval_ms == 1500
    assert loaded.overlay_opacity == 200
    assert loaded.side_to_move == "black"
    assert loaded.use_mock_capture is True


def test_calibration_round_trip(tmp_path):
    store = ConfigStore(tmp_path)
    calibration = BoardCalibration(
        logical_x=100,
        logical_y=50,
        logical_size=800,
        physical_x=125,
        physical_y=62,
        physical_size=1000,
        screen_name="DISPLAY1",
        dpr=1.25,
        orientation="black",
    )
    store.save_calibration(calibration)

    loaded = store.load_calibration()
    assert loaded == calibration
    assert loaded.physical_rect == (125, 62, 1000, 1000)


def test_invalid_json_falls_back_to_defaults(tmp_path):
    store = ConfigStore(tmp_path)
    store.settings_path.write_text("{not json", encoding="utf-8")
    assert store.load_settings() == AppSettings()

    store.calibration_path.write_text(json.dumps({"logical_x": 1}), encoding="utf-8")
    assert store.load_calibration() is None
