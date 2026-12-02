from pathlib import Path

from drivepulse_app import sandbox


def test_state_dir_native_ignores_xdg_state_home(monkeypatch, tmp_path):
    """Natively the data stays where it always was, even with XDG_STATE_HOME set."""
    monkeypatch.delenv("OBD_LOG_DIR", raising=False)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "elsewhere"))
    monkeypatch.setenv("HOME", str(tmp_path))
    assert sandbox.state_dir(in_flatpak=False) == Path(tmp_path) / ".local" / "state" / "drivepulse"


def test_state_dir_flatpak_uses_app_state_home(monkeypatch, tmp_path):
    monkeypatch.delenv("OBD_LOG_DIR", raising=False)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / ".var/app/de.cais.DrivePulse/.local/state"))
    assert sandbox.state_dir(in_flatpak=True) == tmp_path / ".var/app/de.cais.DrivePulse/.local/state/drivepulse"


def test_state_dir_override_wins(monkeypatch, tmp_path):
    monkeypatch.setenv("OBD_LOG_DIR", str(tmp_path / "custom"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    assert sandbox.state_dir(in_flatpak=True) == tmp_path / "custom"
    assert sandbox.state_dir(in_flatpak=False) == tmp_path / "custom"
