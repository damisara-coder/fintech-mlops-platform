import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "pipeline.py"


def _load():
    spec = importlib.util.spec_from_file_location("pipeline", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _package(folder, text=b"a\nb\n", model=b"\x00\x01"):
    (folder / "x.py").write_bytes(text)
    (folder / "model.joblib").write_bytes(model)
    manifest = {"files": {
        "x.py": {"sha256": hashlib.sha256(b"a\nb\n").hexdigest()},
        "model.joblib": {"sha256": hashlib.sha256(b"\x00\x01").hexdigest()},
    }}
    (folder / "MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")


def test_check_package_accepts_crlf_text_files(tmp_path, monkeypatch):
    mod = _load()
    monkeypatch.setattr(mod, "CHAMPION", tmp_path)
    _package(tmp_path, text=b"a\r\nb\r\n")
    mod.check_package()


def test_check_package_rejects_changed_model(tmp_path, monkeypatch):
    mod = _load()
    monkeypatch.setattr(mod, "CHAMPION", tmp_path)
    _package(tmp_path, model=b"autre modele")
    with pytest.raises(SystemExit):
        mod.check_package()


def test_check_package_rejects_missing_file(tmp_path, monkeypatch):
    mod = _load()
    monkeypatch.setattr(mod, "CHAMPION", tmp_path)
    _package(tmp_path)
    (tmp_path / "x.py").unlink()
    with pytest.raises(SystemExit):
        mod.check_package()