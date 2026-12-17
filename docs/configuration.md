# Configuration

Nobody needs to edit a file. Everything a normal setup needs is in the dashboard; the
environment is for servers and Docker setups that want a value fixed in place.

**In the dashboard**, stored in the database and changed while the app runs:

| What | Where | Environment variable that overrides it |
|---|---|---|
| Searches, places for alerts, routing, watches, blocked sellers | Searches, Alerts, Watchlist | none |
| Telegram bot token | Alerts: paste it when adding Telegram, or on the Telegram bot card | `TELEGRAM_BOT_TOKEN` |
| Dashboard password | Settings, Password | `WEB_AUTH_TOKEN` |
| Who can open the dashboard | Settings, "Allow my phone and other devices" | `WEB_HOST` |
| Time zone, theme, update checks, health check link | Settings | `TIMEZONE` (the dashboard's choice wins over it) |
| The AI verdict: which model, its key, the daily spending limit and the verdict's language | Settings, AI verdict ([docs/ai.md](ai.md)) | none |
| A search's wish for the AI, what the AI does with it, and whether it sees the photos | The search's editor, AI verdict | none |

**The environment wins when it says something.** If one of the three overridable variables
is set, in the environment or in the `.env` file, the app uses it and the dashboard shows it
as set by the environment, with no control to change it. A dashboard switch that silently
overrode a compose file or a service unit would come back wrong at the next deploy.

**Everything else is environment only**: where the database is, how often to check, how to
log, ports. Read once at startup and listed below. The dashboard lists every one of them,
read-only, under Settings, Advanced, with its value and whether it came from the
environment, the `.env` file or the default.

## Environment variables

Every variable is prefixed `VINTED_BOT_`. All of them are optional except where noted.
[`.env.example`](../.env.example) has the same list with comments, ready to copy. With
Docker, set them in the `environment:` block of `docker-compose.yml` and run
`docker compose up -d` afterwards.

A `VINTED_` name the app doesn't know, such as a typo or a `VINTED_SNIPER_` line from an
older version, is ignored, and the log lists it at startup. Other programs' variables in a
shared `.env` (`PUID` and the like) are ignored without a word. A value it can't use stops it with a
one-paragraph message naming the setting and what is wrong with it.

Besides the environment, the app reads a file called `.env` **in the folder you start it
from** (the current directory, not the folder the app is installed in). Variables set in
the environment win over the file. So start it from the folder that holds your own `.env`,
and be aware that starting it inside another checkout of this project picks up that
checkout's `.env`, Telegram token and all.

### Storage

| Variable | Default | What it does |
|---|---|---|
| `DB_PATH` | see below | Where the SQLite file lives. Already set to `/data/app.db` in the container. |
| `ITEM_RETENTION_DAYS` | `30` | Delete stored listings older than this. Does not cause anything to be re-sent: what each search and each seller watch has already seen is kept separately, in a much smaller form. |
| `KEEP_RAW_JSON` | `false` | Keep each listing's full API payload. Handy when debugging a parsing problem; stores more seller data than notifications need. |

Unset outside a container, the database goes in `./data/app.db` **if that file already
exists**, so upgrading from 1.x keeps your searches where they are. Otherwise it goes in
your user data folder: `~/.local/share/vinted-bot/app.db` on Linux,
`~/Library/Application Support/vinted-bot/app.db` on macOS,
`%LOCALAPPDATA%\vinted-bot\app.db` on Windows. That way it no longer matters which
folder you start the app from. `vinted-bot migrate` prints the path it used.

### Time

| Variable | Default | What it does |
|---|---|---|
| `TIMEZONE` | this computer's time zone | IANA time zone such as `Europe/Paris`, used for quiet hours, the stats page and the time stamps in the log (with their UTC offset). Falls back to the standard `TZ` variable, then to the computer's own zone (UTC if it can't be told). A `TZ` it can't read, such as the POSIX forms `:/etc/localtime` or `CET-1CEST,M3.5.0,M10.5.0/3`, is logged as a warning and the computer's own zone used instead. The dashboard's settings page can override it. |

### Checking

| Variable | Default | What it does |
|---|---|---|
| `POLL_DEFAULT_INTERVAL_S` | `5` | Seconds between checks for a newly added search. Per-search values override it. The shortest is 1. |
| `FRESHNESS_WINDOW_MIN` | `20` | How old a listing can be and still count as new. Two things use it. A listing the app can tell was already on Vinted longer ago than this is skipped (see below). And when a search has not completed a check for longer than this (or three of its intervals, if that is longer), because the app was off, the computer asleep or Vinted refusing, the first check back records what is there **without announcing it**, then carries on as normal. A search's own "ignore listings older than" setting overrides it. |
| `FIRST_RUN_MODE` | `silent` | What a brand-new search does first time: `silent` notifies nothing, `newest` sends exactly one listing so you can confirm delivery works. |
| `REQUEST_TIMEOUT_S` | `15` | How long to wait for Vinted before giving up on one request. |

How "already on Vinted" is known: Vinted's search results no longer say when a listing was
posted, but listing ids are handed out in upload order across the whole site. Every check
remembers the newest id it saw and when, so any lower id was provably online by then. That
is enough to skip, say, a month-old listing whose price was just cut into a search's range.
It cannot date a listing newer than anything the app has seen, which is why a gap in
checking is caught up without alerts rather than guessed at: anything uploaded while the app was
not looking is recorded, not announced.

How fast that is, measured in November 2026: Vinted's search shows a new upload 15 to 30
seconds after the seller posts it. It also answers each search from a cache it refreshes
every two minutes, shared by everyone asking that search, so reloading a search shows
listings up to two minutes late. The app lowers the search's lowest price by less than a
cent, a different amount on each check: that changes nothing about the results (a listing
at exactly your lowest price still matches) but is enough for the cache to treat it as a new
search, so every check sees listings as Vinted indexes them.
With the default 5 seconds between checks, an alert goes out within a few seconds of a
listing reaching Vinted's search. Checking every second shaves about two seconds off that.
Vinted's search no longer says when a listing went up, so notifications show when the app
found it, labelled "found" rather than "listed".

### Staying unblocked

| Variable | Default | What it does |
|---|---|---|
| `MAX_SEARCHES_PER_S` | `8` | At most this many requests to Vinted leave this computer per second. Despite the name it covers everything: searches, seller profiles, listing pages, new sessions, the search editor's lookups, and every redirect. Any more wait their turn. What an alert is waiting for gets a head start of a few seconds on searches, so a low limit mostly makes checks less frequent; with seller filters, alerts can still arrive later, because each new listing's seller takes one request. Vinted answered 12 searches a second from one address without complaint and started refusing at 20. |
| `SESSION_ROTATE_MINUTES` | `60` | Start a fresh anonymous session after this long. Blocks track session age more than request rate. |
| `HTTP_IMPERSONATE` | `false` | Make requests present a real browser's TLS fingerprint. Needs the `impersonate` extra. Only worth turning on if you are being blocked while the same search loads fine in a browser. |
| `PROXY_FILE` | unset | Path to a text file of proxy URLs, one per line (blank lines and `#` comments ignored). Used in turn; one that gets refused sits out for ten minutes. If all of them are sitting out, requests go direct rather than not at all. Rarely needed. |

### Noticing problems

| Variable | Default | What it does |
|---|---|---|
| `WATCHDOG_STALE_CYCLES` | `10` | Checks with no new listing before a search is treated as stuck, but only if other searches on the same site are still finding things. |
| `WATCHDOG_ACTION` | `warn` | `warn` logs it; `rotate` also starts a fresh session. |
| `OUTBOX_EXPIRY_MINUTES` | `60` | Discard notifications that could not be delivered within this window. |

The watchdog also watches whole sites. When every search on a Vinted site has failed for 15
minutes (refused with a 403, rate limited, or unreachable), destinations with status
notices on get one message about it, and one more when checks work again. It doesn't repeat
in between.

### Telegram

| Variable | Default | What it does |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | unset | Normally pasted on the dashboard's Alerts page, which checks it with Telegram and starts the bot at once. Set here, it wins over the dashboard's and cannot be changed there. From [@BotFather](https://t.me/BotFather). |

### Dashboard

| Variable | Default | What it does |
|---|---|---|
| `WEB_ENABLED` | `true` | The dashboard. Turn it off if you only use the CLI. |
| `WEB_AUTH_TOKEN` | unset | A dashboard password fixed by the environment. Normally the password is set in Settings, Password (stored as a salted scrypt fingerprint, never the password itself), and turning on phone access asks for one. Set here, it wins over that one and Settings cannot change it. Generate with `openssl rand -hex 32`. Either way: signing in gives that browser a random session (30 days) that signing out revokes; changing the password signs every browser out; after five wrong passwords from one address, sign-in waits 15 minutes. Forgot the dashboard's own password? `vinted-bot reset-password` prints a new one. |
| `WEB_HOST` | `127.0.0.1` | Unset, the Settings switch "Allow my phone and other devices" decides: `127.0.0.1` (this computer only) or `0.0.0.0` (every device on your network; visitors from the internet are refused, see `WEB_ALLOW_PUBLIC`, and the switch refuses to turn on where the network hands out only public addresses). The switch takes effect at once: the web server listens again on the new address inside the running app, no restart. It needs a password, and the password cannot be removed while it is on. Set here, it wins over the switch; widen it only behind a reverse proxy you trust. |
| `WEB_PORT` | `8000` | |
| `WEB_PUBLIC_URL` | unset | The address the dashboard is reachable at from wherever you read your alerts. Set it when the dashboard sits behind a reverse proxy or a tunnel. It becomes the Dashboard link in Discord, Telegram and Apprise alerts. Unset, the link would be `http://<WEB_HOST>:<WEB_PORT>` (`127.0.0.1` for a `0.0.0.0` bind), and an address that only works on the computer itself (`localhost`, `127.0.0.1`) is left out of alerts altogether, since it would do nothing on a phone. So with the defaults, and in Docker, alerts carry no Dashboard link until this is set. Its host name is also one the dashboard answers to (see `WEB_ALLOWED_HOSTS`). |
| `WEB_ALLOWED_HOSTS` | unset | Extra host names the dashboard answers to, comma-separated, such as `finds.example.org`. The dashboard always answers to `localhost`, `127.0.0.1`, `[::1]`, any IP address (so `http://192.168.1.20:8000` from a phone works), one-word names (`nas`, `umbrel`), the names routers and VPNs hand out (`.local`, `.lan`, `.home`, `.home.arpa`, `.internal`, `fritz.box` and its devices, Tailscale's `.ts.net`) and the host of `WEB_PUBLIC_URL`. Those names only resolve on your own network, so no outside website can take them over. Any other name gets a 400 page that names this setting. That is what stops another website from pointing its own name at your computer and using the dashboard through your browser (DNS rebinding), and it applies however the dashboard is bound, the Docker image's `0.0.0.0` included. Add the name your reverse proxy forwards, if it does not pass the original one on. A public name here (or in `WEB_PUBLIC_URL`) also counts as `WEB_ALLOW_PUBLIC=true`. |
| `WEB_ALLOW_PUBLIC` | `false` | Whenever the dashboard listens beyond this computer (phone access on, or `WEB_HOST` set), it only serves requests from this computer and private networks: home and office ranges (`10.*`, `172.16-31.*`, `192.168.*`), self-assigned addresses, Tailscale (`100.64.0.0/10`) and their IPv6 counterparts. Anyone else gets a plain 403, even on a network that gives your computer a public address. Docker's port mapping passes requests on from its own private bridge address, so opening a container from your LAN works as before. Behind a reverse proxy the dashboard sees the proxy's address (or, from a proxy on the same machine, the visitor's address it passes on): a proxy that only serves your LAN or Tailscale needs nothing. One that serves the internet is the case for setting `WEB_PUBLIC_URL` to its public address, which you want anyway for the links in alerts, and that lets the internet in. Set this to `true` only when the dashboard is meant to be reachable from the internet some other way, such as a server with only a public address. |

### Updating

How the dashboard's update button and automatic updates behave for each kind of install is
in [Running it somewhere: Updating](self-hosting.md#updating).

| Variable | Default | What it does |
|---|---|---|
| `SUPERVISED` | unset | `launchd`, `systemd` or `windows-launcher`. Says that something starts the app again whenever it exits. The installers set it in the start-at-login entry they write; you only set it yourself if you wrote your own service that restarts the app after any exit (exit code 75 means "updated, start me again"). With it, **Update now** in the dashboard restarts into the new version by itself, and automatic updates can be switched on. |

### Logging and development

| Variable | Default | What it does |
|---|---|---|
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`. |
| `LOG_FORMAT` | `console` | `json` when something else is collecting the logs. |
| `FETCH_MODE` | `live` | `mock` replays recorded responses from disk instead of calling Vinted. |
| `MOCK_SCENARIO_DIR` | unset | Required when `FETCH_MODE=mock`. |
| `TELEMETRY` | `true` | Usage statistics and error reports, as [telemetry.md](telemetry.md) describes. `false` turns them off. Set either way, it wins over the switch under Advanced in the dashboard's Settings. |

## Commands

```
vinted-bot                          open the dashboard, starting vinted-bot first if it
                                       isn't running (same as `vinted-bot open`; prints the
                                       address instead over SSH or without a screen)
vinted-bot open [--no-browser]      the same, spelled out
vinted-bot start                    start it in the background, through the installers'
                                       start-at-login entry when there is one
vinted-bot stop                     stop it; it stays stopped, even at the next login,
                                       until it is opened or started again
vinted-bot restart                  stop, then start
vinted-bot logs [-n N] [-f]         the end of the log the installers' copy writes
vinted-bot address [--allow-network]
                                       where to open the dashboard, with a QR code for a
                                       phone; --allow-network lets devices on your network
                                       in (setting a password if there is none)
vinted-bot shortcuts [--remove]     make (or remove) the vinted-bot icon in Applications,
                                       the Start menu or the apps menu
vinted-bot run [--open]             start watching (what the container runs);
                                       --open also opens the dashboard in your browser
vinted-bot check --url <url>        fetch one search once and print the result
                                       (through PROXY_FILE's proxies, if set)
vinted-bot watch <url> [options]    add a search
vinted-bot searches                 list searches
vinted-bot unwatch <id>             remove one
vinted-bot destination <kind> <target> [--name N] [--status]
                                       add somewhere to send: discord, telegram,
                                       webhook, ntfy or apprise
vinted-bot destinations             list them
vinted-bot export [--format csv|json] [--search ID] [--output FILE]
                                       write found listings for a spreadsheet
vinted-bot backup <file>            write a complete copy of the database to <file>,
                                       safe while the app is running
vinted-bot pair-telegram            print a link that connects a Telegram chat
vinted-bot reset-password           give the dashboard a new password and print it
vinted-bot status                   how each search is doing
vinted-bot migrate                  create or update the database, then exit
vinted-bot heartbeat                exit 0 if the app is alive (the health check)
```

Only one copy runs per database: `vinted-bot run` while another runs says where that one
is and exits. In Docker, start, stop and restart the container instead (`docker compose
up -d`, `stop`, `restart`); the commands above say so.

`export` writes one row per listing a search matched and still keeps, newest first,
leaving out sellers you blocked. The CSV starts with a UTF-8 byte order mark so Excel shows
accents and currency signs properly. `seller_country` is filled in when a seller lookup knew
it. There is no `listed_at` column: Vinted's search no longer says when a listing went up,
and `found_at` is when the app found it.

Options for `watch`:

| Option | Meaning |
|---|---|
| `--name` | What to call it. Defaults to the search text. |
| `--every N` | Seconds between checks for this search. |
| `--max-price N` | Skip anything above this **including buyer protection**. `12,50` works. In the currency of the search's own site; see below for searches on several sites. |
| `--min-price N` | Skip anything below this total. |
| `--exclude a,b,c` | Skip listings whose title or brand contains any of these words. Whole words, ignoring case and accents; end one with `*` to match any ending (`part*`). Add a price to skip a word only above or below it: `pokemon > 15` skips Pokémon listings that cost more than 15 with buyer protection and keeps the cheaper ones. |
| `--include a,b\|c` | The title or brand must contain every one of these. `b\|c` accepts either. Ignores case and accents, and matches the beginning of a word: `jean` matches `jeans` and `Jeans`. Put a word in double quotes (`'"jean"'` in a shell) to require exactly that word. A trailing `*` is no longer needed, and still accepted. |
| `--regex PATTERN` | The title must match this regular expression (case-insensitive). Checked when you save it. |
| `--min-rating N` | Skip sellers rated under N stars (0 to 5). |
| `--min-reviews N` | Skip sellers with fewer than N reviews. |
| `--skip-unrated` | Skip sellers with no reviews yet. |
| `--skip-business` | Skip sellers Vinted marks as a business. |
| `--countries FR,BE` | Only sellers in these countries. |
| `--deal N` | Only alert when the total is at least N% under what this search usually finds. Everything is still recorded, which is how "usually" is learned; it needs 15 finds in two weeks before it alerts at all. |
| `--max-age N` | Ignore listings the app can tell were already on Vinted N minutes ago, and catch up without alerts after a gap longer than that (overrides `FRESHNESS_WINDOW_MIN` for this search; see above for how age is known). |
| `--quiet 23:00-07:00` | Quiet hours, in `TIMEZONE`. Windows through midnight work. |
| `--quiet-mode hold\|drop\|silent` | During quiet hours: hold alerts until the window ends (default), drop them (they still show in the dashboard), or send them without a sound. |
| `--also-on de,be` | Run the same search on other country sites too. A listing seen on two sites is announced once. |
| `--color`, `--notes`, `--tags` | For your own bookkeeping; the colour tints this search's alerts and chips. |
| `--to 1,2` | Destination ids to notify. Without it, the search goes to **every active destination, including ones you add later**. |

Seller country and rating filters read the seller's public member page, once a week per
seller, and only for listings that passed every other filter. Those lookups are paced so
Vinted doesn't refuse them, so on a busy search a listing whose seller hasn't been looked
up yet waits for a later check, for up to the search's freshness window; a seller seen
before comes from the cache straight away. If Vinted refuses lookups, they pause, and the
waiting listings stay waiting rather than being judged without the seller. When a seller
was looked up, its rating, review count and country also appear in the alert.

Listings a search skipped are logged with the reason in the search's **Not sent** list, so
the dashboard can answer "why did I not get this one?": prices with their currency, a
listing the app could tell was too old (`too_old`), a seller still waiting to be looked
up and why, and the rest.

**Price limits on several sites.** The minimum and maximum price are in the currency of the
search's own site (zł for a vinted.pl search). With `--also-on` sites that use another
currency, those listings are converted with the European Central Bank's daily reference
rates before comparing. The rates are fetched at most once a day, and only while some
search spans more than one currency. A listing in a currency with no known rate is skipped,
and Not sent says so.

## Adding a search

Search on Vinted, set your filters, copy the address bar, and paste that URL into the
dashboard or `vinted-bot watch`. The dashboard can also build the URL for you, from
Vinted's own categories, brand autocomplete and filters.

Any country site works: `vinted.fr`, `.de`, `.nl`, `.co.uk`, `.com`, and the rest. The site
you copied from is the site it watches, and the links you get back point there too. Tracking
parameters are stripped, so pasting the same search twice counts as one search.

**The same link twice.** Adding a link that is already watched is refused, in the
dashboard, with `vinted-bot watch` and with Telegram's `/add` alike, and the message names
the search that already watches it. To watch the same link with different filters or
destinations, use **Duplicate** on that search and change the copy. Editing a search
without changing what it fetches (its link, filters in the link, or sites) keeps what it has
already seen and its typical price; only a real change to the search starts it afresh.

**Words to skip.** A search's "Skip titles with these words" leaves out any listing whose
title or brand has one of them. Add a price to skip a word only above or below it:
`pokemon > 15` leaves out Pokémon listings that cost more than 15 with buyer protection and
keeps the cheaper ones; `lot < 5` leaves out lots under 5. Words that should be skipped in
every search, such as `replica`, go in Settings, under "Words left out of every search",
and take the same price rules.

## Destinations

Where to get each kind of target:

| Kind | Setup |
|---|---|
| `discord` | In your server: Settings → Integrations → Webhooks → New Webhook → Copy URL. Nothing to invite, nothing to host. `vinted-bot destination discord` checks that it is a webhook link, like the dashboard does. |
| `telegram` | In the dashboard: Alerts, Add a place, Telegram. It walks you through making a bot with [@BotFather](https://t.me/BotFather), checks the token you paste, then gives you a link that connects your chat (no chat id to look up). From the command line, `vinted-bot pair-telegram` prints the same link. |
| `ntfy` | A topic name, or the full topic address (`https://ntfy.example.org/my-topic`) for your own server. Install the ntfy app; no account. The public ntfy.sh server allows about 250 messages a day per internet address, so it suits focused searches; use Telegram or Discord for busy ones. |
| `apprise` | Email, Slack, Pushover, Gotify, Matrix and more: one [Apprise URL](https://github.com/caronc/apprise/wiki) per service, such as `mailtos://user:app-password@gmail.com`. |
| `webhook` | Any URL you control: n8n, Home Assistant, a script. Payload below. |

`--status` also sends status notices there: the watchdog's warnings, a whole site failing
and recovering, "a new version is out" (once per release, with how to install it) and
"updated itself". The first destination you create gets them on by
default, from the dashboard, setup, Telegram pairing or the command line. A notice that
can't be delivered (no network, the service down) is tried again, in order, for up to a
day.

Each search can go to its own set of destinations, so a Discord channel for one thing and
your phone for another is normal. A search you have not routed anywhere goes to every
active destination, including ones added later, so the order you set things up in does not
matter. Watches follow the same rule: a watch can be sent to chosen destinations, and
otherwise goes to every active one. When two searches match the same listing, each
destination still hears about it once.

**One Discord place, a channel per search.** A webhook can only post to its own channel and
that channel's threads: that is Discord's rule. To give searches channels of their own, set
up a Discord bot once, under Alerts, Discord bot. It takes about five minutes:

1. Open [Discord's developer page](https://discord.com/developers/applications), pick New
   Application and give it a name. Alerts in those channels show that name.
2. Open Bot, pick Reset Token, copy the token and paste it on the Alerts page.
3. Press "Add it to my server" and pick your server. The link asks for the permissions
   alerts need and nothing else: view channels, send messages (also in threads) and embed
   links. If your place pings a role or everyone, it asks for that too; when you set the
   ping later, press the button again to add it.

Then tick the place in a search's "Where alerts go" and paste a link to any channel, thread
or forum post. "Send a test" next to it tries it before you save. A private channel needs
the bot added in its own settings, under Permissions. The place keeps its webhook: searches
without a channel of their own, status messages and the webhook's own threads still go
through it, with the name and picture you set. The bot uses the name and picture it has on Discord. It only
posts; it doesn't read messages.

**When a channel stops working,** because it was deleted, or the bot lost access, its
alerts go to the place's main channel instead, and a message there says once what is wrong.
The Alerts page and the search show it too. The channel is tried again with every alert, so
it picks up by itself once it works. Telegram topics do the same.

**One webhook, a thread per search.** A search can post to its own Discord thread or
Telegram topic of a place, so one webhook can feed an Apple thread, a Samsung thread and a
Xiaomi thread. Tick the place in the search's "Where alerts go" and paste the thread's link
(Copy Link in Discord or Telegram) or its number. A search without one posts to the place's
own thread, or to the main channel. When two searches with different threads match the
same listing, it goes to the thread of the search that found it first.

**What alerts show.** Each place chooses the parts of its alerts on the Alerts page,
under Options, What alerts show: the photo, the typical price and deal badge, size,
condition, brand, the seller, the search name, the buttons and so on. Three parts are off
until a place switches them on, because Vinted's search results don't include them and each
costs a request to Vinted per alert: the shipping cost and the start of the description
(read from the listing's page, once for every place that shows them) and the seller's
country (read from the seller's profile, kept for a week). If Vinted doesn't answer within
five seconds, the alert goes out without them.

What is stored per destination. The dashboard and `vinted-bot destination` fill these in
for you:

| Kind | Fields |
|---|---|
| `discord` | `url` (destinations made by 1.x stored it as `webhook_url`, which still works), optionally `style` (`card`, `compact` or `classic`), `mention` (`<@&role id>` for a role, `<@user id>` for a person, `@everyone` or `@here`), `ping_tiers` (which tiers ping the mention; `[steal]` by default, so only steals ping), `silent` (never make a sound), `thread_id` (a thread, or with a bot any channel), `username`, `avatar_url` |
| `telegram` | `chat_id`, optionally `thread_id` for a forum topic (1.x's `message_thread_id` still works), `style` (`photo`, or `gallery` for every photo, read from the listing's page), `silent` |
| `ntfy` | `topic` (or a full topic `url`), optionally `server`, `token` and `priority` (1 to 5). While the server's daily limit is reached, the destination is paused and the Alerts page shows why. |
| `webhook` | `url`, optionally `secret` (signs every request, see below) and `headers` |
| `apprise` | `urls`: a list of [Apprise](https://github.com/caronc/apprise/wiki) addresses, for email, Slack, Pushover, Gotify, Matrix and the rest. The dashboard builds the email one from an address, a provider and an app password, or from a mail server you name. |

Discord, Telegram, ntfy and Apprise places also take `show`, the parts of an alert that
differ from the defaults, such as `{"typical": false, "description": true}`. The parts are
`photo`, `typical`, `asking`, `margin`, `size`, `condition`, `brand`, `seller`,
`favourites`, `found`, `search`, `ai`, `shipping`, `description`, `seller_country`,
`message`, `dashboard`, `price_check`, `photo_search` and `actions`; the last five are
buttons, and not every kind of place has every one.

Every kind also takes `tiers`, the kinds of listing it wants (`steal`, `deal`, `normal`; all
three by default), and `silent_tiers`, the ones to deliver without a sound. A listing a
destination did not want is set aside as skipped, with the reason, and not counted as a
failed delivery. 1.x's `deals_only` (the same as `tiers: [steal, deal]`) still works, and
so does `min_deal_pct`, a custom bar for how far under the typical price a listing must be,
except on a destination whose `tiers` include `normal`: that one takes everything, so the
bar has nothing to filter.

Those apply to **search listings only**. Watch alerts (a price drop, a sale, a reservation,
a removal, a followed seller's new upload) were asked for one by one, so tiers never filter
them out. Whether a destination gets them at all is its own key, `watch_alerts`: `true` by
default, `false` keeps them away from, say, a steals-only channel.

When several ntfy alerts are waiting at once, they go out as one push listing them, which
keeps a busy search inside ntfy.sh's daily allowance. In quiet hours' `silent` mode, Apprise
sends without a sound where the service has such a setting, and webhook items say
`"silent": true`.

## The webhook payload

A plain webhook destination receives a POST like this. The shape is treated as a contract:
it changes only with a version bump, because other people's automations depend on it.

Each POST carries the listings of **one search**, or of **one watch**, so `search` always
names where they came from. For watch alerts (price drops, sales, a followed seller's new
uploads) `search` is the watch's label and `search_id` is `null`, as it is for the sample
listing a test sends. A status notice, for destinations that asked for them, is
`{"version": 2, "status": "<message>"}` with no items.

```json
{
  "version": 2,
  "search": "nike air max",
  "search_id": 3,
  "items": [
    {
      "id": 9683334896,
      "site": "vinted.fr",
      "title": "Nike Air Max 90",
      "url": "https://www.vinted.fr/items/9683334896-nike-air-max-90",
      "brand": "Nike",
      "size": "42",
      "condition": "Very good",
      "price": "15.00",
      "total_price": "16.45",
      "currency": "EUR",
      "photo_url": "https://images.vinted.net/...",
      "listed_at": null,
      "seller": "someone",
      "seller_rating": 0.93,
      "links": {
        "message_seller": "https://www.vinted.fr/inbox/want_it?receiver_id=12345678&item_id=9683334896",
        "buy": "https://www.vinted.fr/items/9683334896"
      },
      "kind": "listing",
      "search_id": 3,
      "detected_at": 1792000000,
      "photos": ["https://images.vinted.net/...", "https://images.vinted.net/..."],
      "previous_price": null,
      "typical_price": "27.50",
      "deal_pct": 40,
      "deal_tier": "steal",
      "margin": null,
      "favourites": 12,
      "seller_profile": {
        "id": 12345678,
        "login": "someone",
        "url": "https://www.vinted.fr/member/12345678",
        "stars": 4.7,
        "reviews": 128,
        "country": "FR"
      },
      "silent": false,
      "ai": null
    }
  ]
}
```

Version 2 keeps every version 1 field with the same name and meaning, and adds the rest.
`links.buy` is the listing itself: Vinted only makes a checkout page once the buyer
presses Buy now there, so no link can open checkout directly.

| Field | Meaning |
|---|---|
| `kind` | `listing` (a search found it), `price_drop`, `sold`, `reserved`, `removed` (a watched listing changed) or `seller_upload` (a followed seller listed it). |
| `search_id` | The search's id, or `null` for watch alerts. Also at the top level. |
| `detected_at` | When this search found the listing, as Unix seconds. |
| `photos` | Every photo, largest size. |
| `previous_price` | For `price_drop`: the price before the drop, as the listing's own page shows it. That page carries no buyer-protection figure, so this is the asking price, and `total_price` is `null` on watch alerts. |
| `typical_price` | This search's median total price for what it finds, when the listing was found. `null` until it has 15 finds in two weeks. |
| `deal_pct` | How far under `typical_price` the total is, in percent (negative when over). |
| `deal_tier` | `steal`, `deal` or `normal`: the tiers a destination's `tiers` setting names. |
| `margin` | What reselling would leave, from the search's resale price, fee and shipping. `null` without one. |
| `favourites` | How many people favourited the listing. |
| `seller_profile` | The seller's id, login, profile link, rating out of five, review count and country (an ISO code such as `FR`), as far as known: rating, reviews and country come from the seller lookup that country and rating filters do. |
| `silent` | `true` when the alert should make no sound: quiet hours in `silent` mode, or a tier in the destination's `silent_tiers`. |
| `ai` | The [AI verdict](ai.md), when the search has a wish and the verdict was ready before the alert left (always, unless the model was slow, with "Only alert on a match"); otherwise `null`. Its fields: `decision` (`alert`, `maybe` or `skip`), `summary`, `reasons`, `fair_price_low` and `fair_price_high` (whole units of `currency`, or `null`), `currency`, `price_label` (`bargain`, `good`, `fair`, `high` or `unknown`), `red_flags`, `ask_seller`, `language` and `model`. A verdict that arrives later is not sent again. |

`price` is what the seller asks. `total_price` is what you pay. Filters and displays use the
second one. `listed_at` is the photo time, which Vinted's search results no longer give, so
it is usually `null`; `detected_at` is the honest "found it" time.

### Signed requests

With a `secret` set on the destination, every request carries two headers:

```
X-Vinted-Bot-Timestamp: 1792000000
X-Vinted-Bot-Signature: sha256=<hex>
```

The signature is the HMAC-SHA256, under the secret, of the timestamp, a full stop, and the
raw request body: `"<timestamp>." + body`. Recompute it over the body exactly as received
(before parsing the JSON) and compare in constant time. Refusing timestamps more than a few
minutes old stops someone replaying a request they captured. In Python:

```python
import hashlib, hmac


def genuine(secret: str, timestamp: str, body: bytes, signature: str) -> bool:
    expected = hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256)
    return hmac.compare_digest(f"sha256={expected.hexdigest()}", signature)
```

## RSS

Each search has a feed at `/rss/<search id>.xml`, so with the defaults:

```
http://localhost:8000/rss/1.xml
```

If the dashboard has a password, feed readers cannot sign in, so the feed address carries a key
instead: `/rss/1.xml?key=<feed key>`. The key is a random value of its own, not your
password, made the first time it is needed. Copy the whole address from the "RSS feed of
this search" link on the search's page in the dashboard. Anyone with that address can read
the feed, so keep it to yourself.
