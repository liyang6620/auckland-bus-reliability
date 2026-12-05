"""Select runtime composition at the adapter boundary."""

from __future__ import annotations

import os

from aklbus.adapters.replay import AwsContractReplayAdapter, LocalReplayAdapter


def replay_adapter() -> LocalReplayAdapter | AwsContractReplayAdapter:
    environment = os.environ.get("AKLBUS_ENV", "local").lower()
    if environment == "local":
        return LocalReplayAdapter()
    if environment == "aws":
        return AwsContractReplayAdapter()
    raise ValueError("AKLBUS_ENV must be 'local' or 'aws'")
