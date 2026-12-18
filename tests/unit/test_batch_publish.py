import json
import os
from datetime import date
from pathlib import Path

import pytest

from creditlens.batch import publish
from creditlens.batch.publish import LockBusyError

DAY = date(2026, 12, 18)
VERSION = "scorecard-1.0.0"


def _result(path: Path, marker: str, valid: bool = True) -> Path:
    path.mkdir(parents=True)
    (path / "results").mkdir()
    (path / "results" / "part-0.parquet").write_text(marker)
    if valid:
        (path / "manifest.json").write_text(json.dumps({"marker": marker}))
    return path


def _marker(final: Path) -> str:
    return (final / "results" / "part-0.parquet").read_text()


def test_a_directory_without_manifest_is_never_valid(tmp_path: Path) -> None:
    broken = _result(tmp_path / "a", "x", valid=False)
    good = _result(tmp_path / "b", "y")
    assert not publish.is_valid_result(broken)
    assert publish.is_valid_result(good)
    assert not publish.is_valid_result(tmp_path / "inexistente")


def test_swap_replaces_the_old_result_and_cleans_the_trash(tmp_path: Path) -> None:
    final = publish.key_dir(tmp_path, DAY, VERSION)
    _result(final, "velho")
    staging = _result(tmp_path / ".staging" / "novo", "novo")
    publish.swap_into_place(tmp_path, staging, final)
    assert _marker(final) == "novo"
    assert not staging.exists()
    assert list((tmp_path / ".trash").iterdir()) == []


def test_swap_failure_puts_the_old_result_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    final = publish.key_dir(tmp_path, DAY, VERSION)
    _result(final, "velho")
    staging = _result(tmp_path / ".staging" / "novo", "novo")
    real_replace = os.replace
    calls = {"n": 0}

    def flaky(src: str | Path, dst: str | Path) -> None:
        calls["n"] += 1
        if calls["n"] == 2:  # a troca do preparo para o destino
            raise OSError("disco cheio")
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", flaky)
    with pytest.raises(OSError, match="disco cheio"):
        publish.swap_into_place(tmp_path, staging, final)
    assert _marker(final) == "velho" and publish.is_valid_result(final)


def test_recovery_removes_only_this_keys_stale_staging(tmp_path: Path) -> None:
    mine = tmp_path / ".staging" / f"{DAY}_{VERSION}_abc123-1a2b3c4d"
    other = tmp_path / ".staging" / f"2026-12-19_{VERSION}_abc123-1a2b3c4d"
    for path in (mine, other):
        path.mkdir(parents=True)
    publish.recover_key(tmp_path, DAY, VERSION)
    assert not mine.exists() and other.exists()


def test_recovery_restores_the_trash_when_the_destination_is_missing(tmp_path: Path) -> None:
    final = publish.key_dir(tmp_path, DAY, VERSION)
    trash = _result(tmp_path / ".trash" / f"{final.parent.name}-{final.name}-deadbeef", "salvo")
    assert trash.exists() and not final.exists()
    publish.recover_key(tmp_path, DAY, VERSION)
    assert _marker(final) == "salvo" and publish.is_valid_result(final)


def test_recovery_prefers_a_valid_destination_and_drops_the_trash(tmp_path: Path) -> None:
    final = publish.key_dir(tmp_path, DAY, VERSION)
    _result(final, "atual")
    _result(tmp_path / ".trash" / f"{final.parent.name}-{final.name}-deadbeef", "velho")
    publish.recover_key(tmp_path, DAY, VERSION)
    assert _marker(final) == "atual"
    assert list((tmp_path / ".trash").iterdir()) == []


def test_recovery_replaces_an_invalid_destination_with_the_trash(tmp_path: Path) -> None:
    final = publish.key_dir(tmp_path, DAY, VERSION)
    _result(final, "pela-metade", valid=False)
    _result(tmp_path / ".trash" / f"{final.parent.name}-{final.name}-deadbeef", "salvo")
    publish.recover_key(tmp_path, DAY, VERSION)
    assert _marker(final) == "salvo"


def test_lock_refuses_a_second_holder_and_releases(tmp_path: Path) -> None:
    with publish.key_lock(tmp_path, DAY, VERSION):
        with (
            pytest.raises(LockBusyError, match="2026-12-18"),
            publish.key_lock(tmp_path, DAY, VERSION),
        ):
            pytest.fail("não deveria entrar")
        with publish.key_lock(tmp_path, date(2026, 12, 19), VERSION):  # outra chave não bloqueia
            pass
    with publish.key_lock(tmp_path, DAY, VERSION):  # liberada ao sair
        pass
