from app.model_loader import CanaryPredictor


class Fake:
    def __init__(self, version):
        self.version = version

    def predict(self, req):
        return {"model_version": self.version}


def _canary(percent, draw):
    return CanaryPredictor(Fake("stable"), Fake("canary"), percent, rng=lambda: draw)


def test_zero_percent_always_stable():
    assert _canary(0, 0.0).predict(None)["model_version"] == "stable"


def test_hundred_percent_always_canary():
    assert _canary(100, 0.99).predict(None)["model_version"] == "canary"


def test_five_percent_threshold():
    assert _canary(5, 0.04).predict(None)["model_version"] == "canary"
    assert _canary(5, 0.06).predict(None)["model_version"] == "stable"


def test_version_is_stable_version():
    assert _canary(5, 0.5).version == "stable"