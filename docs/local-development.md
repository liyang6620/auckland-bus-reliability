# Local target runbook

The local target requires no AWS or Databricks account. It is an acceptance environment,
not a continuous collector.

## Safety limits

- Run `scripts/local_preflight.ps1` before Compose. It requires at least 20 GiB free on C
  and a D-drive data root.
- `pipeline` uses 1792 MiB Spark driver memory (below the 2 GiB ceiling) and a
  2304 MiB container limit.
  Pipeline, web, and watched collector total 2560 MiB, below the 3 GiB ceiling.
- The web port defaults to `127.0.0.1:8081`; it is not exposed on the LAN. Set
  `AKLBUS_WEB_PORT` only if that loopback port is also occupied.
- The collector profile is disabled by default, has no restart policy, and exits within
  `AKLBUS_RUN_MINUTES` (maximum 120). Start it only while watching the terminal.
- Do not configure autostart, a Windows scheduled task, sleep prevention, or an
  unattended local run.
- Before the first image build, verify Docker Desktop's disk-image/build-cache location
  is on D. The repository cannot enforce this host-level Docker setting.

## Offline end-to-end acceptance

```powershell
$env:AKLBUS_DATA_ROOT = "D:\akl-bus-reliability"
$env:PIP_CACHE_DIR = "$env:AKLBUS_DATA_ROOT\cache\pip"
$env:TMP = "$env:AKLBUS_DATA_ROOT\tmp"
$env:TEMP = "$env:AKLBUS_DATA_ROOT\tmp"
./scripts/local_preflight.ps1 -DataRoot $env:AKLBUS_DATA_ROOT
./.venv/Scripts/python.exe ./scripts/generate_local_fixture.py
docker compose run --rm pipeline
./.venv/Scripts/python.exe ./scripts/verify_local_gold_hash.py
docker compose up -d web
```

Open <http://127.0.0.1:8081>. Stop the site with `docker compose down`. The Spark input
stream uses `availableNow`, a persistent checkpoint, and Delta bronze/silver/gold
tables. For the bounded local target it deterministically rebuilds all three layers
from the retained raw snapshots whenever new files arrive.

## Watched AT collection

Keep the key only in ignored `.env`. Make sure no AWS collector is active during an
extra local test if the combined weekly request count could approach 35,000.

```powershell
$env:AKLBUS_DATA_ROOT = "D:\akl-bus-reliability"
$env:AKLBUS_RUN_MINUTES = "60" # 1..120
docker compose --profile watched-collector up --build collector
```

The terminal must remain attended. `Ctrl+C` stops the container. The collector writes
gzip protobuf snapshots and logs only status, byte count, and the non-sensitive file
name.

