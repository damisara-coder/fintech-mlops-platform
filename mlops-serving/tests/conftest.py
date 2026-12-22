import pytest

ENV_VARS = (
    "MODEL_URI", "CANARY_URI", "CANARY_PERCENT", "SIMULATE_DELAY_MS", "SIMULATE_ERROR_RATE",
    "ENABLE_ADMIN", "EXPLAIN_PARAMS", "MODEL_FALLBACK_DUMMY",
)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """Chaque test démarre sans variable d'environnement du service (modèle factice)."""
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)