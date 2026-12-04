"""SEED_SAMPLE_OPS is off by default and can never seed fake operations on a deployment."""
from app.config import Settings, settings
from app.startup_checks import validate_config


def test_the_default_is_off():
    assert Settings.model_fields["SEED_SAMPLE_OPS"].default is False


def test_it_is_honoured_locally_when_asked(monkeypatch):
    monkeypatch.setattr(settings, "SEED_SAMPLE_OPS", True)
    monkeypatch.setattr(settings, "ENV", "development")
    assert settings.seed_sample_ops is True


def test_it_is_ignored_on_a_deployment(monkeypatch):
    monkeypatch.setattr(settings, "SEED_SAMPLE_OPS", True)
    monkeypatch.setattr(settings, "ENV", "production")
    assert settings.seed_sample_ops is False
    monkeypatch.setattr(settings, "ENV", "development")
    monkeypatch.setattr(settings, "DATABASE_URL", "postgresql+asyncpg://u:p@db/x")
    assert settings.seed_sample_ops is False, "Postgres counts as deployed even without ENV"


def test_a_deployment_that_still_sets_it_is_warned(monkeypatch):
    monkeypatch.setattr(settings, "SEED_SAMPLE_OPS", True)
    monkeypatch.setattr(settings, "ENV", "production")
    _, warn = validate_config()
    assert any("SEED_SAMPLE_OPS" in w for w in warn)
