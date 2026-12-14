"""Self-healing: on a CloudWatch alarm (via SNS), force fresh Lambda environments."""
import json
import os
import time

import boto3

lam = boto3.client("lambda")


def handler(event, context):
    target = os.environ["TARGET_FUNCTION"]
    for record in event.get("Records", []):
        alarm = json.loads(record["Sns"]["Message"])
        if alarm.get("NewStateValue") != "ALARM":
            continue
        print(f"Alarm {alarm.get('AlarmName')} fired: {alarm.get('NewStateReason')}")
        cfg = lam.get_function_configuration(FunctionName=target)
        env = cfg.get("Environment", {}).get("Variables", {})
        env["RESTARTED_AT"] = str(int(time.time()))  # config change = new execution environments
        lam.update_function_configuration(FunctionName=target, Environment={"Variables": env})
        print(f"Remediation applied to {target}")
    return {"ok": True}
