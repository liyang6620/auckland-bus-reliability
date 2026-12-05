"""Read Project B Volume usage and compare cloud event bytes to D-drive replay."""

import argparse
import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOLUME = "/Volumes/workspace/akl_bus_landing/realtime"


def env_values():
    result = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            result[key.strip()] = value.strip().strip('"').strip("'")
    return result


def fetch(host, token, path, *, directory=False):
    prefix = "/api/2.0/fs/directories/" if directory else "/api/2.0/fs/files"
    encoded = urllib.parse.quote(
        path.strip("/") if directory else path, safe="" if directory else "/"
    )
    req = urllib.request.Request(host + prefix + encoded,
                                 headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(req, timeout=45) as response:
        return response.read()


def usage(host, token):
    pending = [VOLUME + "/raw", VOLUME + "/events"]
    total = files = 0
    while pending:
        path = pending.pop()
        try:
            data = json.loads(fetch(host, token, path, directory=True))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                continue
            raise
        for item in data.get("contents", []):
            if item.get("is_directory"):
                pending.append(str(item["path"]))
            else:
                total += int(item.get("file_size") or 0)
                files += 1
    return total, files


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("hours", nargs="*")
    args = parser.parse_args()
    env = env_values()
    host = env["DATABRICKS_HOST"].rstrip("/")
    token = env["DATABRICKS_TOKEN"]
    total, files = usage(host, token)
    matches = []
    for hour in args.hours:
        if len(hour) != 10 or not hour.isdecimal():
            raise ValueError("invalid hour")
        local = list((ROOT / "work/stage2-replay-week").glob("*/" + hour + ".jsonl.gz"))
        if len(local) != 1:
            raise RuntimeError("local replay event file missing or ambiguous")
        path = (VOLUME + "/events/hourly/" + hour[:4] + "/" + hour[4:6]
                + "/" + hour[6:8] + "/" + hour[8:10] + ".jsonl.gz")
        cloud = fetch(host, token, path)
        matches.append({"hour": hour, "match": hashlib.sha256(cloud).digest() ==
                        hashlib.sha256(local[0].read_bytes()).digest(),
                        "bytes": len(cloud)})
    result = {"volume_bytes": total, "volume_files": files, "hashes": matches}
    print(json.dumps(result))
    if total >= 700 * 1024 * 1024 or any(not item["match"] for item in matches):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
