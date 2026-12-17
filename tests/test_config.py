import pytest

from quote_desk.config import DEFAULT_REVIEW_THRESHOLD, load_settings


def test_blank_values_are_unset(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("MATCH_REVIEW_THRESHOLD", " ")
    settings = load_settings(env_file=None)
    assert settings.api_key is None
    assert settings.review_threshold == DEFAULT_REVIEW_THRESHOLD


def test_api_key_is_not_in_repr(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "not-a-real-key")
    assert "not-a-real-key" not in repr(load_settings(env_file=None))


def test_threshold_out_of_range(monkeypatch):
    monkeypatch.setenv("MATCH_REVIEW_THRESHOLD", "1.5")
    with pytest.raises(ValueError):
        load_settings(env_file=None)
