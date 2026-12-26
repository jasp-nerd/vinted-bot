---
title: Command line
description: Every vinted-bot command an agent needs to add searches, add places for alerts and check that they work.
---
Everything the dashboard does for searches and alerts also works from a terminal. With Docker, put `docker compose exec vinted-bot` in front.

```sh
# Does the connection to Vinted work? Prints what one search returns.
vinted-bot check --url "https://www.vinted.fr/catalog?search_text=levis+501&price_to=35"

# A place for alerts. The target is a secret: read it from the user's environment.
vinted-bot destination discord "$DISCORD_WEBHOOK_URL" --name "Finds"

# A search, with a limit that includes buyer protection.
vinted-bot watch "https://www.vinted.fr/catalog?search_text=levis+501" \
  --name "Levi's under 35" --max-price 35 --exclude "kids,shorts" --min-rating 4

# How is each search doing?
vinted-bot status
```

| Command | What it does |
|---|---|
| `watch URL` | Add a search |
| `searches`, `unwatch ID` | List searches, remove one |
| `destination KIND TARGET` | Add a place: `telegram`, `discord`, `ntfy`, `webhook` or `apprise` |
| `destinations` | List places |
| `status` | Say how each search is doing |
| `export --format json` | Print the listings it found |
| `backup FILE` | Copy the database safely while the app runs |
| `start`, `stop`, `restart`, `logs` | Run it in the background |

Useful options for `watch`:

| Option | What it does |
|---|---|
| `--every 5` | Seconds between checks |
| `--max-price 35` | Skip anything above this, buyer protection included |
| `--include 501` | Words the title must have |
| `--exclude "for parts"` | Words to skip |
| `--countries FR,BE` | Only sellers in these countries |
| `--also-on de,be` | Run the search on other Vinted sites too |
| `--deal 20` | Only alert at 20% or more under typical |
| `--quiet 23:00-07:00` | Hold alerts during these hours |
| `--to 1,2` | Send to these places only |

`vinted-bot watch --help` lists the rest.
