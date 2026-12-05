from __future__ import annotations

import importlib
import sys
import types
from unittest.mock import Mock


def load_shutdown(monkeypatch):  # noqa: ANN001
    lambda_client = Mock()
    lambda_client.get_function_concurrency.return_value = {
        "ReservedConcurrentExecutions": 1
    }
    scheduler_client = Mock()
    scheduler_client.get_schedule.return_value = {
        "Name": "collect",
        "GroupName": "group",
        "ScheduleExpression": "rate(1 minute)",
        "FlexibleTimeWindow": {"Mode": "OFF"},
        "Target": {"Arn": "target", "RoleArn": "role"},
        "State": "ENABLED",
        "ScheduleExpressionTimezone": "UTC",
    }
    boto3 = types.SimpleNamespace(
        client=lambda name: lambda_client if name == "lambda" else scheduler_client
    )
    monkeypatch.setitem(sys.modules, "boto3", boto3)
    sys.modules.pop("guardrail.shutdown", None)
    module = importlib.import_module("guardrail.shutdown")
    return module, lambda_client, scheduler_client


def configured_shutdown(monkeypatch):  # noqa: ANN001
    shutdown, lambda_client, scheduler_client = load_shutdown(monkeypatch)
    monkeypatch.setenv("TARGET_FUNCTIONS", "collector,publisher")
    monkeypatch.setenv("TARGET_SCHEDULES", "collect,publish")
    monkeypatch.setenv("SCHEDULE_GROUP", "group")

    return shutdown, lambda_client, scheduler_client


def test_shutdown_sets_reserved_concurrency_to_zero(monkeypatch) -> None:
    shutdown, lambda_client, _ = configured_shutdown(monkeypatch)

    result = shutdown.handler({}, object())

    assert result == {"event": "budget_shutdown_complete", "changed_count": 4}
    assert lambda_client.put_function_concurrency.call_count == 2
    lambda_client.put_function_concurrency.assert_any_call(
        FunctionName="collector", ReservedConcurrentExecutions=0
    )
    lambda_client.put_function_concurrency.assert_any_call(
        FunctionName="publisher", ReservedConcurrentExecutions=0
    )


def test_shutdown_disables_schedules(monkeypatch) -> None:
    shutdown, _, scheduler_client = configured_shutdown(monkeypatch)

    result = shutdown.handler({}, object())

    assert result["changed_count"] == 4
    assert scheduler_client.update_schedule.call_count == 2
    assert all(
        call.kwargs["State"] == "DISABLED"
        for call in scheduler_client.update_schedule.call_args_list
    )


def test_shutdown_is_idempotent_when_already_stopped(monkeypatch) -> None:
    shutdown, lambda_client, scheduler_client = configured_shutdown(monkeypatch)
    lambda_client.get_function_concurrency.return_value = {
        "ReservedConcurrentExecutions": 0
    }
    scheduler_client.get_schedule.return_value["State"] = "DISABLED"

    result = shutdown.handler({}, object())

    assert result == {"event": "budget_shutdown_complete", "changed_count": 0}
    lambda_client.put_function_concurrency.assert_not_called()
    scheduler_client.update_schedule.assert_not_called()


def test_shutdown_repeated_trigger_converges_without_more_writes(monkeypatch) -> None:
    shutdown, lambda_client, scheduler_client = configured_shutdown(monkeypatch)
    function_states = iter(
        [
            {"ReservedConcurrentExecutions": 1},
            {"ReservedConcurrentExecutions": 1},
            {"ReservedConcurrentExecutions": 0},
            {"ReservedConcurrentExecutions": 0},
        ]
    )
    lambda_client.get_function_concurrency.side_effect = lambda **_: next(function_states)
    schedule_states = iter(["ENABLED", "ENABLED", "DISABLED", "DISABLED"])

    def schedule(**_):
        row = dict(scheduler_client.get_schedule.return_value)
        row["State"] = next(schedule_states)
        return row

    scheduler_client.get_schedule.side_effect = schedule

    first = shutdown.handler({}, object())
    second = shutdown.handler({}, object())

    assert first["changed_count"] == 4
    assert second["changed_count"] == 0
    assert lambda_client.put_function_concurrency.call_count == 2
    assert scheduler_client.update_schedule.call_count == 2


# Repeated invocations intentionally converge on the same disabled state.
