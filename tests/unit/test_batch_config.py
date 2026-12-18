from pathlib import Path

import pytest

from creditlens.batch.config import BatchConfigError, BatchSettings


def test_dsn_becomes_a_jdbc_url_with_credentials_apart() -> None:
    env = {
        "POSTGRES_DSN": "postgresql://creditlens:s3nha%40x@db.local:5433/carteira",
        "BATCH_OUTPUT_DIR": "/tmp/saida",
    }
    settings = BatchSettings.from_env(env)
    assert settings.jdbc_url == "jdbc:postgresql://db.local:5433/carteira"
    assert settings.jdbc_user == "creditlens"
    assert settings.jdbc_password == "s3nha@x"
    assert settings.output_dir == Path("/tmp/saida")


def test_password_is_never_shown_in_repr_or_url() -> None:
    settings = BatchSettings.from_env({"POSTGRES_DSN": "postgresql://u:segredo@h/db"})
    assert "segredo" not in repr(settings)
    assert "segredo" not in settings.jdbc_url


def test_defaults_and_port() -> None:
    settings = BatchSettings.from_env({"POSTGRES_DSN": "postgresql://u:p@h/db"})
    assert settings.jdbc_url == "jdbc:postgresql://h:5432/db"
    assert settings.output_dir == Path("./data/batch")


def test_output_dir_override_wins() -> None:
    env = {"POSTGRES_DSN": "postgresql://u:p@h/db", "BATCH_OUTPUT_DIR": "/a"}
    assert BatchSettings.from_env(env, output_dir=Path("/b")).output_dir == Path("/b")


def test_missing_dsn_is_a_clear_error() -> None:
    with pytest.raises(BatchConfigError, match="POSTGRES_DSN"):
        BatchSettings.from_env({})


@pytest.mark.parametrize("dsn", ["mysql://u:p@h/db", "postgresql://h/db", "postgresql://u:p@h"])
def test_unusable_dsn_is_a_clear_error(dsn: str) -> None:
    with pytest.raises(BatchConfigError, match="POSTGRES_DSN"):
        BatchSettings.from_env({"POSTGRES_DSN": dsn})
