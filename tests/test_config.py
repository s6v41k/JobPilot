import pytest

from app.config import Settings, load_settings


def test_defaults_without_env(monkeypatch):
    for var in ("OLLAMA_MODEL", "NUM_CTX", "ADZUNA_APP_ID", "ADZUNA_APP_KEY"):
        monkeypatch.delenv(var, raising=False)
    # Don't let the developer's real .env leak into the test.
    monkeypatch.setattr("app.config.load_dotenv", lambda *a, **k: None)
    s = load_settings()
    assert s.num_ctx == 8192
    assert s.adzuna_configured is False


def test_env_overrides(monkeypatch):
    monkeypatch.setattr("app.config.load_dotenv", lambda *a, **k: None)
    monkeypatch.setenv("OLLAMA_MODEL", "llama3.2:3b")
    monkeypatch.setenv("NUM_CTX", "4096")
    monkeypatch.setenv("ADZUNA_APP_ID", "abc")
    monkeypatch.setenv("ADZUNA_APP_KEY", "def")
    s = load_settings()
    assert s.ollama_model == "llama3.2:3b"
    assert s.num_ctx == 4096
    assert s.adzuna_configured is True


def test_localhost_becomes_numeric_address(monkeypatch):
    """'localhost' costs ~2 s per new connection on Windows (IPv6 timeout): use 127.0.0.1."""
    from app.config import normalize_host
    assert normalize_host("http://localhost:11434") == "http://127.0.0.1:11434"
    assert normalize_host("http://192.168.1.5:11434") == "http://192.168.1.5:11434"
    monkeypatch.setattr("app.config.load_dotenv", lambda *a, **k: None)
    monkeypatch.setenv("OLLAMA_HOST", "http://localhost:11434")
    assert load_settings().ollama_host == "http://127.0.0.1:11434"


def test_runtime_update_and_unknown_key():
    s = Settings()
    s.update(ollama_model="x:1b", think=True)
    assert s.ollama_model == "x:1b" and s.think is True
    with pytest.raises(KeyError):
        s.update(nope=1)


def test_auto_refresh_can_be_switched_off(monkeypatch):
    """Tests and rehearsals must not use up the open-data portal's daily request limit."""
    from app.config import load_settings
    monkeypatch.setenv("AUTO_REFRESH", "0")
    assert load_settings().auto_refresh is False
    monkeypatch.setenv("AUTO_REFRESH", "true")
    assert load_settings().auto_refresh is True
    monkeypatch.delenv("AUTO_REFRESH")
    assert load_settings().auto_refresh is True
