"""Idempotent first-layer budget shutdown Lambda."""

from __future__ import annotations

import json
import os

import boto3

_lambda = boto3.client("lambda")
_scheduler = boto3.client("scheduler")


def handler(event: object, context: object) -> dict[str, object]:
    del context
    changed: list[str] = []
    for function_name in os.environ["TARGET_FUNCTIONS"].split(","):
        current = _lambda.get_function_concurrency(FunctionName=function_name)
        if current.get("ReservedConcurrentExecutions") == 0:
            continue
        _lambda.put_function_concurrency(
            FunctionName=function_name, ReservedConcurrentExecutions=0
        )
        changed.append(f"function:{function_name}")
    group = os.environ["SCHEDULE_GROUP"]
    for schedule_name in os.environ["TARGET_SCHEDULES"].split(","):
        current = _scheduler.get_schedule(Name=schedule_name, GroupName=group)
        if current.get("State") == "DISABLED":
            continue
        update = {
            key: current[key]
            for key in (
                "Name",
                "GroupName",
                "ScheduleExpression",
                "FlexibleTimeWindow",
                "Target",
            )
        }
        update["State"] = "DISABLED"
        optional_fields = (
            "Description",
            "EndDate",
            "KmsKeyArn",
            "ScheduleExpressionTimezone",
            "StartDate",
        )
        for optional in optional_fields:
            if optional in current:
                update[optional] = current[optional]
        _scheduler.update_schedule(**update)
        changed.append(f"schedule:{schedule_name}")
    result = {"event": "budget_shutdown_complete", "changed_count": len(changed)}
    print(json.dumps(result))
    return result
