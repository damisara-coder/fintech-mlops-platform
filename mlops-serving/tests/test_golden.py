"""Rejoue les cas 'golden' de P2 sur app/uncertainty.py (contrat d'incertitude, section 3)."""
import json
from pathlib import Path

import pytest

from app.uncertainty import apply

PKG = Path(__file__).resolve().parents[2] / "ml-research" / "artifacts" / "champion"
PARAMS = json.loads((PKG / "uncertainty.json").read_text(encoding="utf-8"))["params"]
CASES = json.loads((PKG / "golden_cases.json").read_text(encoding="utf-8"))["cases"]


@pytest.mark.parametrize("case", CASES)
def test_golden(case):
    out, exp = apply(case["input_probability"], PARAMS), case["expected"]
    assert out["is_uncertain"] == exp["is_uncertain"]
    assert out["decision"] == exp["decision"]
    assert out["prediction"] == exp["prediction"]
    for k in ("probability", "uncertainty_score"):
        assert out[k] == pytest.approx(exp[k], abs=1e-9)
    assert out["interval"] == pytest.approx(exp["interval"], abs=1e-9)