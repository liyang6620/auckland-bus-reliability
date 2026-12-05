import pytest

from aklbus.adapters.replay import AwsContractReplayAdapter, LocalReplayAdapter
from aklbus.runtime import replay_adapter


def test_local_runtime(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AKLBUS_ENV", "local")
    assert isinstance(replay_adapter(), LocalReplayAdapter)


def test_aws_runtime(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AKLBUS_ENV", "aws")
    assert isinstance(replay_adapter(), AwsContractReplayAdapter)


def test_unknown_runtime_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AKLBUS_ENV", "production")
    with pytest.raises(ValueError, match="AKLBUS_ENV"):
        replay_adapter()
