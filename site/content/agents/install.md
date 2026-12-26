---
title: Install from a script
description: Install, update or remove vinted-bot from a script, on macOS, Linux, Windows or Docker.
---
macOS and Linux:

```sh
curl -LsSf {{base}}/install.sh | sh -s -- --no-browser
```

Windows PowerShell:

```powershell
$env:VINTED_BOT_NO_BROWSER = 1
powershell -ExecutionPolicy ByPass -c "irm {{base}}/install.ps1 | iex"
```

Docker:

```sh
curl -fsSLO {{raw}}/docker-compose.yml
docker compose up -d
```

No admin rights are needed. It asks nothing when there is no terminal to ask in, starts the app and serves the dashboard on `http://localhost:8000`.

| Variable | What it does |
|---|---|
| `VINTED_BOT_AUTOSTART=no` | Don't start at login |
| `VINTED_BOT_NO_BROWSER=1` | Don't open the dashboard at the end |
| `VINTED_BOT_WEB_PORT=8001` | Use another port |
| `VINTED_BOT_DATA_DIR=/path` | Keep the database and log somewhere else |

Run the same command again to update. Add `--uninstall` on macOS and Linux, or set `VINTED_BOT_UNINSTALL=1` on Windows, to remove it. The searches are kept.
