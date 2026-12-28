# Changelog

Every release, newest first. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and versions follow [Semantic Versioning](https://semver.org/). Each version's section here
becomes the text of its GitHub release, so write it for the people running the app.

## [Unreleased]

## [2.7.3] - 2026-12-28

### Fixed

- **A damaged link gets an explanation instead of an error page.** Pasting a Vinted link with
  a stray square bracket in the site's name now asks you to copy it again.

## [2.7.2] - 2026-12-17

### Fixed

- **Brands with a short name can be found.** Typing "Rab" under Brand showed Paco Rabanne and
  Peter Rabbit but not Rab itself. The brand you typed in full now comes first, and the list
  can be longer than the 10 brands Vinted suggests.
  ([#74](https://github.com/jasp-nerd/vinted-bot/issues/74))

## [2.7.1] - 2026-12-17

### Added

- **Each search in its own Discord channel, from one place.** A webhook can only post to its
  own channel and that channel's threads. Set up a Discord bot once, under Alerts, and any
  search can post to any channel, thread or forum post in your server: paste its link under
  "Where alerts go". Your webhook stays as it is, for everything else. The dashboard walks
  you through it in about five minutes.
- **Send a test to a search's own channel, thread or topic**, next to the field, before you
  save it.

### Fixed

- **Alerts are no longer lost when a Discord thread or Telegram topic can't be posted to**,
  because it was deleted or closed, or the link was to another channel. They go to the main
  channel instead, and a message there says what is wrong. Saving a search now checks the
  Discord link too.

## [2.7.0] - 2026-12-17

### Added

- **See what's already on Vinted for a search**
  ([#61](https://github.com/jasp-nerd/vinted-bot/issues/61), thanks @Valendrew). Alerts
  only cover what's listed after you add a search. **Available now** on a search's page
  shows what matches at this moment, cheapest first, by your filters on price, words and
  condition. It reads one page per country site, only when you open it, and says when there
  may be more. After Vinted refuses a request, it pauses for ten minutes, or longer if
  Vinted asks.

### Changed

- **The speed limit covers every request to Vinted**, not just searches
  ([#62](https://github.com/jasp-nerd/vinted-bot/issues/62), thanks @Valendrew). Seller
  profiles, listing pages, new sessions and the search editor's lookups used to go out on
  top of `VINTED_BOT_MAX_SEARCHES_PER_S`, so lowering it after Vinted blocked you did less
  than it promised. Most setups won't notice. If yours makes close to 8 requests a second,
  checks come a little less often; what an alert is waiting for gets a head start.

### Fixed

- **The Finds page stays fast when you leave it open**
  ([#64](https://github.com/jasp-nerd/vinted-bot/issues/64), thanks @HMD-RT). It kept every
  new find and its photo until the browser slowed down. It now holds on to the newest ones
  and lets go of the oldest; **Show older finds** brings those back.
- **Finds sorted by price or deal stay sorted.** New finds used to land on top whatever
  they cost. They still pop up as they come in; reload the page to see them in place.

## [2.6.0] - 2026-12-07

### Added

- **Choose what each place's alerts show.** On the Alerts page, open **What alerts show**
  on a Telegram, Discord, ntfy or Apprise place and tick the parts you want: the photo,
  the typical price and deal badge, the margin, size, condition, brand, seller, favourites,
  where and when it was found, the search name, and each button. The sample next to it
  follows your choice. Three parts are off by default because each costs a request to
  Vinted per alert: the **description**, the **shipping cost** and the **seller's country**.
  If Vinted is slow to answer, the alert goes out without them rather than late.
- **One Discord webhook, a thread per search.** When a search sends to Discord, paste a
  link to a thread (right-click it, Copy Link) or its number under the place, and that
  search's alerts go to that thread. Telegram groups with topics work the same way. Threads
  are kept when you duplicate a search.
- **Price rules on words to skip.** `pokemon > 15` skips Pokémon listings over 15 and keeps
  the cheaper ones; `< 5` works the other way. The price is the one you pay, buyer
  protection included, in the search's currency.
- **Words left out of every search,** in Settings. A word there, with or without a price
  rule, applies to every search, so you don't have to add "replica" to each one.
- **Skip business sellers,** a switch on a search next to the other seller filters, and
  `--skip-business` on the command line.

### Fixed

- **Searches by ISBN find what Vinted finds again**
  ([#55](https://github.com/jasp-nerd/vinted-bot/issues/55), thanks @Valendrew). To get
  fresh results past Vinted's two-minute search cache, vinted-bot padded the search words
  with spaces, which broke Vinted's ISBN lookup. It now nudges the lowest price by a
  fraction of a cent instead, which leaves the words alone and changes no result.

## [2.5.1] - 2026-12-06

### Added

- **Telegram suggests the bot's commands** when you type `/` in a chat with it
  ([#52](https://github.com/jasp-nerd/vinted-bot/issues/52)). The menu is registered at
  every start.

### Fixed

- **Telegram commands come back after a network that was down at startup**
  ([#50](https://github.com/jasp-nerd/vinted-bot/issues/50)). After a reboot where the
  network came up a little late, /status, /list and the buttons on alerts got no answer
  until the app restarted. The bot now tries again, waiting longer each time, up to five
  minutes.
- **A delivered Telegram status notice no longer logs an error**
  ([#51](https://github.com/jasp-nerd/vinted-bot/issues/51)), which made Telegram look
  broken while every notice arrived.

## [2.5.0] - 2026-12-04

### Added

- **AI verdict, optional and off by default.** Write what you want in a search's
  editor, in your own words, and a language model reads each new find and adds a line to
  its alert: a match, a maybe or not it, why, and a fair price for the total with buyer
  protection, plus anything worth checking. The alert goes out first; Telegram and
  Discord alerts are edited when the verdict arrives, and finds get an AI chip in the
  dashboard. "Only alert on a match" waits at most 8 seconds and lists what it skipped
  under Not sent. Connect OpenRouter in one click in Settings, AI verdict (Claude Haiku
  5.5 by default), paste a key from OpenAI, Gemini or Groq, use Ollama or LM Studio on
  your own computer, or the Codex CLI with a ChatGPT plan. A daily spending limit of $0.50
  is on by default, and verdicts can be in English, French or Dutch. Webhooks get the
  verdict as `ai`. See [docs/ai.md](docs/ai.md).
- **Add to a group** and **Add to a channel** buttons when connecting Telegram, and
  channels can be connected at all. The code to send names the bot, so it reaches it in a
  group that has other bots in it.

### Changed

- **A search is called stuck after an hour with nothing new, not ten minutes,** and
  vinted-bot only says so instead of also starting a fresh Vinted session. Narrow searches
  go ten minutes without a listing all the time, so most setups got the warning daily. Set
  `VINTED_BOT_WATCHDOG_ACTION=rotate` for the old behaviour.

### Fixed

- **The dashboard works again on a fresh install.** Every page said "Internal Server
  Error" since a library vinted-bot uses (opentelemetry-api 1.46) changed under FastAPI
  on 4 December. vinted-bot doesn't use that part of FastAPI, so it is now switched off.
- **Alerts whose sender crashed are tried again** instead of waiting, marked as sending,
  until the next restart, by which time they had usually expired.
- **A search Vinted keeps refusing is paused** with a status notice and the reason on its
  page. A search whose filters Vinted turns down, or an endpoint Vinted moved, was asked
  again every few seconds forever; both now back off.
- **The health check only stays green while searches are being checked.** Docker's health
  check and an uptime monitor stayed green while every search had stopped.
- **A session made through a proxy stays on that proxy after a restart**, instead of its
  cookie being replayed from your own address. Only a fingerprint of the proxy is stored,
  never its address, which can hold a password.
- **Duplicating a search, switching a place off and adding a search can no longer be left
  half-done** by a crash, and the command line adding the same link at the same moment as
  the dashboard can't make two copies. A half-duplicated search could send to every place.
- **The dashboard reads the database apart from the writer**, so it never shows something
  a moment before it is undone, and isn't held up by every write.
- **Pruning old listings keeps one an alert is still waiting to send.**
- **A webhook's answer is taken for what it means.** A 400 was retried six times with the
  same payload, a 401 or 403 never switched the place off, and a 429's Retry-After was
  ignored. A 408 or 425 is tried again.
- **An Apprise place with several addresses no longer sends an alert twice** to the
  services that got it when another failed.
- **Telegram is paced per chat**, so two topics of one group no longer send twice what
  Telegram allows that group, and a digest counts as one message against the bot's
  budget, not one per listing.
- **A Telegram place keeps its choices** (which deals, the style) when its chat sends the
  pairing code.
- **Cheapest and Best deal sort every stored find**, not only the newest 240, and a page
  of finds no longer comes up short when it held a blocked seller's listings.
- **Settings asks for the password length it actually requires** (10 characters, not 8).
- **A form saved without JavaScript comes back to its page** with the outcome shown,
  instead of a page of raw JSON.
- **Setup no longer carries webhook links and email passwords from step to step in the
  page**; they stay on the server until setup saves them.
- A busy setup writes to the database less: a session's request count at most once a
  minute, and the id clock's latest time without a scan on every check.
- **All photos on Telegram shows every photo.** Vinted's search gives only a listing's
  first photo, so a place set to All photos showed one. It now reads each listing's page
  for the rest, which makes those alerts a moment slower; if the page can't be read, the
  alert goes with the one photo. The option is new, so it stays off unless you choose it.
- **Telegram places can be told apart**
  ([#39](https://github.com/jasp-nerd/vinted-bot/issues/39)). The name typed when adding
  one is kept, a place left unnamed is named after its chat, and each says which chat it
  is: "Private chat: Anna", "Group: Family group, topic Sneakers". A place added earlier
  gets its chat's name the next time vinted-bot starts, and every place can be renamed
  under its Options.
- **Busy Telegram and Discord setups no longer lose alerts to rate limits.** Being asked
  to wait counted as a failed try, so a setup sending more than Telegram allows gave up on
  alerts that only needed to wait their turn. They now wait, and expire if they wait too
  long.
- **A refused Vinted homepage no longer stops every search on that site.** When a search
  went quiet, vinted-bot dropped the session all searches were using before it had a new
  one, and tried again every two minutes while Vinted kept refusing. It now keeps the
  working session until a new one is ready, and tries once.
- A Telegram group keeps getting alerts after Telegram turns it into a supergroup (it does
  that when a group gets topics or a public link), instead of every alert being refused.
- "Send a test" on a place set to All photos shows a slideshow. The test listing had a
  single photo, so the test looked as if that setting did nothing.
- Deleting a search while it was being checked logged a crash.
- On Windows, a browser leaving the dashboard mid-page printed a long error that meant
  nothing.

## [2.4.0] - 2026-11-26

vinted-bot is easier to get back to and to keep up to date: an icon opens the dashboard,
Stop in Settings keeps it stopped, and installs from the installers update themselves at
night. Message seller works again, and Buy, which Vinted no longer allows a link to, is
gone. Windows got a round of fixes thanks to its first testers.

### Added

- **A vinted-bot icon to open it again.** The installers (and installs that update
  themselves) put one in Applications and Launchpad on a Mac, the Start menu and the
  desktop on Windows, and the apps menu on Linux. It opens the dashboard, starting
  vinted-bot first if it isn't running. Typing `vinted-bot` does the same.
- **Stop vinted-bot**, in Settings, General, or `vinted-bot stop`. It stays stopped, even
  after a restart, until you open it again.
- New commands: `vinted-bot start`, `restart`, `logs` and `address`. `address` shows
  where to open the dashboard with a QR code for your phone, and `--allow-network` lets
  your phone in (with a password).
- **Installing on a Raspberry Pi over SSH** offers to let your phone open the dashboard,
  and prints its address and a QR code, instead of an SSH tunnel.
- **Telegram `/dashboard`** replies with the link to your dashboard, or how to open it
  on your phone.
- The dashboard can be installed as an app with its own window and icon (Settings,
  General, "Use it like an app"), and says how to start vinted-bot when it isn't running.
- Setup's last screen says how to get back to the dashboard later.
- **Setup can skip the search step** ("No search in mind yet? Skip this step"), for
  setting up alerts first and adding a search later.
- **Settings, General: "Show deal badges"** turns off the "24% under typical" badge on
  finds and in alerts. Choosing which alerts to send by price still works.
- **New installs from the installers update themselves**, between 4 and 5 at night, like
  most apps that run in the background. Switch it off in Settings, Updates. Existing
  installs keep what they had.
- **A status alert when a new version is out**, once per release, saying how to install
  it. Until now only the dashboard said so.
- `vinted-bot --version`, `vinted-bot status` and `/api/health` say when a newer version is
  out and how to get it, for scripts and AI assistants that look after the app.
- Usage statistics and error reports, to help find and fix problems sooner. What's
  in them, and how to turn them off, is in [docs/telemetry.md](docs/telemetry.md).

### Fixed

- The Windows installer said "It installed, but didn't start" although vinted-bot was
  running: it checked too quickly for Windows, which tries IPv6 first.
- Installs that updated themselves now stay stopped when stopped; their start-at-login
  entry from an older installer is brought up to date.
- **Message seller** in alerts and on the dashboard opened a page Vinted had removed. It
  now starts a new message to the seller about that listing.
- **Buy** opened "Page not found", so it is gone. Vinted only creates a checkout page
  when you press Buy now on the listing, so no link can open checkout directly. Alerts and
  the dashboard now offer Open on Vinted, where Buy now is one tap, and Message seller.
  The webhook's `links.buy` stays, pointing at the listing.
- **Windows:** a user folder with letters like "ü" in its name no longer breaks
  installing, updating or making the icons.
- **Windows:** vinted-bot no longer opens a PowerShell window at sign-in on Windows 11,
  where closing it stopped vinted-bot. Copies that update themselves get the new Startup
  shortcut too.
- **Windows:** when the icon can't start vinted-bot, it says why in a message instead of
  doing nothing, and writes the details to `vinted-bot-icon.log` next to the database.
- **Windows:** the log file is written as UTF-8, so listing titles in Polish, Czech or
  Lithuanian, and emoji, read correctly in `vinted-bot logs`.

### Changed

- **The installers ask nothing on a Mac or Windows PC.** Starting at login, and on a Mac
  staying awake while plugged in, are on by default and are switches in Settings, General,
  and on setup's last screen, where each is explained. On a Pi installed over SSH, the one
  remaining question explains how to answer it.
- **Only one copy runs at a time.** Starting a second one says where the first is
  instead of checking the same searches twice.
- Alerts' **Dashboard** button now appears when your phone may open the dashboard
  (Settings, Open on your phone), pointing at this computer's address on your Wi-Fi.
- **Settings shows one section at a time.** Pick it in the menu on the left; the request
  for support sits under each section instead of in a section of its own.

## [2.3.0] - 2026-11-22

Alerts are much faster: a new listing usually reaches you 15 to 35 seconds after the seller
posts it, where it could take up to three minutes before.

### Changed

- **Every check sees what Vinted has right now.** Vinted keeps each search's results for
  two minutes and hands the same answer to everyone who asks, so a search could show
  listings up to two minutes late however often it was checked. Each check now asks in a way
  that skips that copy, without changing what the search finds.
- **Checks every 5 seconds by default**, instead of every minute. The search editor offers
  1, 3, 5, 10 and 30 seconds and 1, 5 and 15 minutes; 1 second is the fastest and marked
  "at your own risk". Searches still on the old default of one minute move to 5 seconds;
  any other interval you picked is kept. `VINTED_BOT_POLL_DEFAULT_INTERVAL_S` now accepts
  anything from 1.
- **Never more than 8 searches a second** leave your computer, all searches together; any
  more wait their turn for a moment. Change it with `VINTED_BOT_MAX_SEARCHES_PER_S`.
- A search covering several countries checks them all at once instead of one after another.

### Fixed

- A listing found while another alert was being sent could wait up to two seconds before
  going out. It now goes straight after.
- The dashboard and setup started new searches at one minute even when a shorter default was
  set.
- A search checked often is no longer called "stale" after a minute without new listings:
  that now takes ten minutes, however often it checks.

## [2.2.1] - 2026-11-14

### Fixed

- Searches stopped about an hour after starting, with "served a page but set no
  access_token_web cookie", and only a restart brought them back. Renewing the session
  sent the old session's cookie along, so Vinted never handed out a new one. It no longer
  does. Thanks to @c0coco for the fix (#21, #22).

## [2.2.0] - 2026-10-30

Nobody needs to edit a `.env` file any more. Everything a normal setup needs is in the
dashboard, and takes effect without a restart.

### Added

- **Telegram from the dashboard.** Choose Telegram in setup or on the Alerts page and it
  walks you through making a bot with BotFather, tap by tap. Paste the token, press "Check
  and save": vinted-bot asks Telegram whether it's real, shows your bot's name and starts it
  straight away, so "Connect my chat" works the moment after. A mistyped or made-up token
  gets a clear message instead. The token is kept on your computer and only ever shown
  masked, like `123456789:•••••abcd`. The Telegram bot card on the Alerts page replaces or
  removes it.
- **"Allow my phone and other devices"**, a switch in Settings, on setup's last screen and
  in "Open on your phone". It asks for a password if there isn't one (and suggests an easy
  to type, hard to guess one), then lets devices on your Wi-Fi or home network open the
  dashboard and shows a code to scan and the address to type. It never opens anything to
  the internet. vinted-bot keeps running while it switches: no restart. Switching it off
  keeps the dashboard to this computer again. In Docker the port mapping decides, and
  Settings explains how instead.
- **A dashboard password in Settings**: set one, change it (with the current one), or remove
  it while only this computer can open the page. Changing it signs every other browser out.
  Forgot it? `vinted-bot reset-password` prints a new one.
- **Email to any mail server.** Besides Gmail, Outlook, Yahoo and iCloud, "Another provider,
  or my own mail server" takes the outgoing server, port, encryption and an optional user
  name, so a provider's SMTP details or a relay on your own network work too.
- **Settings, Advanced, "Settings from the environment"** lists every remaining setting
  with its current value and whether it came from the environment, the `.env` file or the
  default, so nothing that shapes the app is hidden.
- `vinted-bot backup <file>` writes a consistent copy of the database, safe while the app
  runs. Copying `app.db` by hand while it runs can give an empty or outdated copy, because
  recent changes still sit in `app.db-wal` beside it; this includes the copy step 2.1.0's
  rename notes describe, so stop the old copy first if you are still moving over.
- An alert to your status destinations when every search on a site has been failing for 15
  minutes (usually Vinted blocking your address), and another when it recovers.
- Alerts show the seller's rating, review count and country when a seller filter looked
  them up.
- Watches can be sent to chosen destinations, and a destination can turn watch alerts off
  (`watch_alerts: false`). Tier settings never filter price drops, sales or a followed
  seller's uploads.
- `vinted-bot destination apprise <address>`.
- **On the Alerts page**: a "Tell me when something stops working" switch on every place,
  a "What it looks like" sample for Discord and Telegram with that place's own options,
  the ntfy server and access token, webhook headers, Discord's thread, name, picture and
  "never buzz", a "Watchlist alerts" switch, and the reason a place is paused.
- **Hidden finds** have their own view on Finds, where each can be put back, and a pill says
  how many new finds arrived while you were scrolled down.
- Setup offers "Only sellers in" your country on the search step, and "Your own app"
  (a webhook) under More options. Watches can be sent to chosen places when added, and
  changed on the Watchlist.

### Changed

- **Email works out of the box**, Docker included: Apprise, which sends it, is now part of
  every install instead of an optional extra.
- `VINTED_BOT_TELEGRAM_BOT_TOKEN`, `VINTED_BOT_WEB_AUTH_TOKEN` and `VINTED_BOT_WEB_HOST` still
  work, for servers and Docker setups that want a value fixed in place. When one is set it
  wins over the dashboard, and the dashboard says it's set by the environment rather than
  offering a control that wouldn't stick.
- A Telegram bot whose token Telegram refuses now stops at once with a clear log line,
  instead of failing quietly until the app shuts down.
- Must-include words match the start of words: "jean" finds "Jeans". Put a word in double
  quotes for that exact word.
- Price limits on a search that runs on sites with another currency convert those listings
  at the European Central Bank's daily rate (fetched once a day, only while such a search
  exists). Without a rate the listing is skipped and "Not sent" says why.
- On busy searches with a seller filter, listings whose seller could not be looked up yet
  wait for later checks instead of being dropped when they leave the first page, and more
  sellers are looked up per check while Vinted allows it.
- The first destination you add gets status notices, which used to reach nobody unless set
  from the command line.
- Adding a link that is already watched is refused everywhere, naming the search that has
  it. Use Duplicate to watch the same link with different filters.
- ntfy: several listings arriving together come as one push, pushes are plain text (the iOS
  app showed markdown as raw characters), and when ntfy.sh's daily limit is used up the
  destination pauses until midnight UTC with the reason on the Alerts page.
- The dashboard answers to `.local` names and one-word host names such as `nas`.
- Unknown `VINTED_` keys and a time zone the app can't read are warnings now, not a refusal
  to start; a bad setting is explained in a sentence instead of a traceback.
- Log timestamps use your time zone. Exports open cleanly in Excel, leave out blocked
  sellers and drop the always-empty `listed_at` column.
- Setup survives a reload, Back and a bookmark: each step's answers are kept, and the test
  is never sent twice. Running setup again reuses a search or place that already exists.
- A duplicated search starts running when you save it, as its message says.
- The search preview says "96+" for a full first page instead of claiming 96 matches, and
  shows its listings once on a phone. The price fields and the list of other countries
  follow the site as soon as it changes or a link to another site is pasted. Brands from
  a pasted link are named where the preview can tell.
- "Not sent" says each reason with its prices in the site's money, on the page rather than
  in a tooltip. Search summaries mention title patterns, review counts, brand-new sellers
  and quiet hours.
- In Docker, Settings and setup's last screen speak to compose and NAS app-store installs
  alike, and no longer ask to keep a laptop awake.
- Dates in the dashboard no longer break Stats and Settings on Windows.

### Fixed

- Saving a search without changing what it looks for no longer starts it over, which
  recorded its next finds silently and reset its typical price.
- Automatic updates work with the daily release check switched off.
- Quiet hours' silent mode reaches Apprise (where the service has a silent option) and the
  webhook (`silent` on each item).
- Listings too old to announce are listed in "Not sent".
- A price-drop alert no longer shows the total from before the drop.
- Watches added from a bare link are named after the listing instead of "Listing 123".
- An old `min_deal_pct` no longer filters a destination set to take every tier.
- The command line refuses destinations the dashboard would refuse, keeps an ntfy topic
  address as an address, and `check` uses the proxy file.
- A test webhook says `"search_id": null` instead of `0`.
- Status notices ("every search on vinted.fr is failing", "back to normal", "updated
  itself") wait and are tried again until they arrive, for up to a day, instead of being
  lost when the network is down. They say when this computer can't reach the internet
  rather than blaming Vinted, give long outages in hours, and no longer count time the
  computer was asleep.
- After the computer wakes from sleep or joins another network, searches check again
  within seconds instead of sitting out a backoff of up to 15 minutes. The banner says how
  long Vinted has been refusing once that outlasts an hour.
- Listings waiting for a seller lookup are kept across restarts and edits that leave the
  search itself alone, and each gets a final verdict in "Not sent", including "too many
  listings waiting: narrow the search or loosen its seller filters".
- Running setup again with a link you already watch keeps that search exactly as it is.
- Include and exclude words match curly and straight apostrophes, quotes and dashes alike.
- A listing found on two country sites is judged once, at its own site's price.
- Exchange rates are fetched as soon as a search spanning currencies starts.
- Telegram pairing says so when Telegram refuses the bot's token, instead of waiting forever.
- Email alerts keep their links in the plain-text part. The test alert is the steal the
  preview shows (so it pings your mention) and opens a real search on Vinted.
- Router and VPN names (`.lan`, `.home`, `.home.arpa`, `.internal`, `fritz.box`,
  Tailscale's `.ts.net`) open the dashboard; the "Unknown address" page is styled.
- Smaller things: Docker-aware password recovery, accurate "where this setting came from"
  labels, no warnings about the installers' own variables, tab counts that count
  everything, reason chips in "Not sent" that filter, setup saying when Vinted didn't
  answer the preview, and command-line errors as sentences instead of tracebacks.

### Security

- With phone access on (or `VINTED_BOT_WEB_HOST` set), the dashboard only serves this
  computer and private networks: home and office ranges, Tailscale and their IPv6
  counterparts. On a network that gives the computer a public address, the sign-in page was
  reachable from the internet; now such visitors get a plain 403, the switch refuses to turn
  on there, and only private addresses are offered to the phone. A reverse proxy serving the
  internet is said with a public `VINTED_BOT_WEB_PUBLIC_URL`, or the new
  `VINTED_BOT_WEB_ALLOW_PUBLIC=true`.
- Dashboard passwords need at least 10 characters.

## [2.1.0] - 2026-10-30

### Changed

- **Renamed to vinted-bot** (from vinted-sniper), the name people search for. Everything
  uses it now: the `vinted-bot` command, the PyPI package `vinted-bot`, the Docker image
  `ghcr.io/jasp-nerd/vinted-bot`, the repository github.com/jasp-nerd/vinted-bot (old links
  redirect), the website vinted-bot.jaspnerd.dev, settings (`VINTED_BOT_...`), the data folder
  (`vinted-bot`), the installers' start-at-login entries, the Docker volume
  (`vinted-bot-data`), the default Discord name and the webhook headers
  (`X-Vinted-Bot-Signature`, `X-Vinted-Bot-Timestamp`). The old names are not read any more,
  so this is a fresh install: install vinted-bot with the commands in the README, uninstall
  the old copy, and rename any settings in your `.env`. To keep your searches, copy the old
  data folder's `app.db` into the new one before the first start.
- The installers' start-at-login entries now tell the app they restart it
  (`VINTED_BOT_SUPERVISED`), and the Windows launcher stays running in the background so it
  can install an update while the app is closed.

### Added

- **Update from the dashboard.** Where the installer set vinted-bot up to start by itself,
  "Update now" installs the new version and restarts into it, and "Install updates by
  itself" (off unless you turn it on) does that between 4 and 5 at night, never while an
  alert is on its way out, then says so in your status alerts. Installed with uv or pipx but
  started by hand, the button installs it and tells you how to restart. Docker and source
  installs are shown the command to run. Updates only ever come from PyPI through uv or
  pipx, and only when GitHub has a newer release; a failed update leaves the running version
  alone and says what went wrong.

### Removed

- The empty `web` extra, kept in 2.0 only so 1.x install commands still worked. The
  dashboard is part of every install.

## [2.0.0] - 2026-10-30

Vinted moved its search to a new address in September 2026, and every earlier version stopped
finding listings. This release works again, and comes with a rebuilt dashboard, many more
filters, new-look alerts and one-line installers for Windows, macOS and Linux. Your searches
and destinations carry over: the database upgrades itself on the first start.

### Fixed

- Searches work again after Vinted's September 2026 move to a new search address
  ([#9](https://github.com/jasp-nerd/vinted-bot/issues/9),
  [#12](https://github.com/jasp-nerd/vinted-bot/issues/12),
  [#14](https://github.com/jasp-nerd/vinted-bot/issues/14)). Filters saved before the move
  keep working, and brand, size and condition show up in alerts again.
- The search builder's filter options load again.
- A listing that turns up in the results after a newer one was announced is no longer
  skipped forever. New listings are now recognised by their id, since Vinted's search stopped
  saying when a photo was taken.
- Excluding a word only matches whole words, ignoring accents and capitals: excluding "art"
  no longer drops "smartphone".
- ntfy alerts with accents or a euro sign in the title no longer fail to send.
- A listing title containing brackets or HTML can no longer turn into a link in ntfy, or load
  an image in an Apprise email.
- Prices read back as "15.00" instead of "15.0", and "12,50" means the same thing in the
  dashboard, the command line and the Telegram bot.
- A database upgrade that fails part-way no longer leaves the database half changed.
- A locked database no longer stops the whole app from its heartbeat.
- A search that has failed since it was added shows as failing, not as starting.
- Restarting no longer fires every search in the same second.
- Starting again after the app was off, the computer asleep or Vinted refusing for a while no
  longer announces a whole page of old listings as new. The first check back records what it
  missed quietly. The same goes for the first check after upgrading from 1.x, which now
  carries on from the newest listing 1.x had seen.
- "Ignore listings older than" (and `watch --max-age`, and `FRESHNESS_WINDOW_MIN`) works
  again: it skips listings the app can tell were already on Vinted that long ago, such as an
  old listing whose price was just cut into range.
- Changing a search's link or sites starts it over quietly, instead of announcing everything
  above where the old search had got to, and its typical price starts again too.
- A listing still for sale after the retention period (30 days) is no longer announced again,
  by a search or by a seller watch.
- A listing two searches match is judged by each search's own typical price, so a narrow
  search's steal is no longer reported as overpriced because a broader search found it
  first.
- When Vinted refuses the homepage itself, a search backs off like for any other refusal
  instead of retrying every 15 seconds. A search that crashes is restarted with growing
  pauses, and tokens that keep being rejected are no longer retried every five seconds.
- When Vinted refuses or rate-limits seller lookups, the app stops asking for a while
  (honouring `Retry-After`), and the listings waiting on one are listed in "Not sent" as
  "seller unknown".
- Alerts a destination did not want (for example a normal listing for a steals-only
  channel) no longer count as failed deliveries on the alerts and stats pages.
- An open dashboard tab no longer misses finds after a quiet month emptied the stored
  listings.
- Watch alerts sent to a webhook are posted one watch at a time, so `search` names the right
  watch.
- **Security:** the dashboard only answers to localhost, IP addresses, the `WEB_PUBLIC_URL`
  host and the new `WEB_ALLOWED_HOSTS`, however it is bound. Before, the Docker image's
  `0.0.0.0` bind switched that check off, which let a web page use a password-less
  dashboard through your browser (DNS rebinding). If you reach the dashboard by a name, add
  it to `VINTED_SNIPER_WEB_ALLOWED_HOSTS`; the error page says so too.
- **Security:** a search name can no longer run script in the stats page's chart tooltips.
- **Security:** in a CSV export, a cell that would start a spreadsheet formula (a title such
  as `=HYPERLINK(...)`) is prefixed with an apostrophe so it shows as text.
- **Security:** signing in to the dashboard gives each browser its own random session, which
  signing out revokes, and changing the password signs everyone out. After five wrong
  passwords from one address, sign-in waits 15 minutes.

### Added

- **A rebuilt dashboard**: a guided setup on first run that ends with a test alert, a live
  feed of finds laid out like Vinted's own grid (save, hide, block the seller), a plain-words
  status for every search, a "Not sent" list showing why each skipped listing was skipped, a
  watchlist, stats, settings, dark mode and a phone layout.
- **More filters**: words the title must contain (with alternatives such as `501|505`), a title
  pattern, a minimum price, seller rating, number of reviews and country, and a seller
  blocklist.
- **Deals**: each search learns its typical price, alerts show how far under it a listing is,
  and a search or a destination can be set to deals only.
- **Quiet hours** per search, in your time zone: hold alerts until the end, drop them, or send
  them without a sound.
- One search can cover several country sites.
- **Watches**: hear when a listing's price drops or it is reserved, sold or removed, and when
  a seller uploads something new.
- **Discord alerts** as cards with a photo gallery, the total price, a deal badge and Buy,
  Message and Open buttons, in the search's colour. Up to three share a message, and bigger bursts become a
  compact digest. Mentions are opt-in.
- **Telegram alerts** as photo cards with buttons, an optional gallery style, and a digest in
  busy groups. A paired chat can `/list`, `/pause`, `/resume`, `/add` and `/remove` searches
  and ask for `/status`.
- Alerts are written in the language of the listing's site (English, French, German, Dutch,
  Spanish, Italian, Polish, Lithuanian and Czech) with prices formatted to match.
- ntfy alerts gain the photo, action buttons and a higher priority for deals.
- **Apprise**, an optional extra, for email, Slack, Pushover, Gotify, Matrix and many more.
- Webhook payloads can be signed with a shared secret (HMAC-SHA256).
- A test button for every destination, and a preview of what its alerts will look like.
- Export found listings as CSV or JSON, from the dashboard or `vinted-sniper export`.
- A notice in the dashboard when a newer version is out (one request to GitHub a day, can be
  turned off), and an optional uptime ping to a service such as healthchecks.io.
- `vinted-sniper run --open` opens the dashboard once it is ready.
- One-line installers for Windows (`install.ps1`) and macOS and Linux (`install.sh`), with
  optional start at login, no Docker and no admin rights.
- Docker: `PUID` and `PGID` to choose who owns the data folder, so NAS shares and cloud
  volumes owned by root work without manual fixes, a `TZ` setting, and an opt-in automatic
  updater.
- Templates for Unraid, Umbrel, CasaOS, Render and Coolify in `deploy/`.
- `llms.txt`, a setup guide an AI assistant can follow to walk someone through installing,
  and a ready-made prompt in the README.
- Issue forms that ask for the version, the status output and the log.

### Changed

- The `latest` image tag now means the newest release. Builds of the main branch are tagged
  `edge`.
- The dashboard is part of every install. `vinted-sniper[web]` still works but is no longer
  needed.
- Outside a container, the database lives in your user data folder (unless `./data/app.db`
  already exists, which keeps being used).
- A search you haven't routed anywhere goes to every active destination, including ones added
  later.
- The same Vinted link can be added twice with different filters, for example to send a
  stricter copy somewhere else.
- The webhook payload is version 2: every version 1 field is still there, with the alert
  kind, deal, photos and seller details added beside them. Each POST holds one search's
  listings, or one watch's. The fields and the signature headers are documented in
  docs/configuration.md.
- **RSS feeds of a password-protected dashboard need the new feed key** instead of the
  password: `?key=<your password>` no longer works, because feed addresses end up in reader
  settings and proxy logs. Copy the new address from the "RSS feed of this search" link on
  the search's page.

## [0.1.0] - 2026-08-16

First version, never tagged as a release: polling with a stale-catalog watchdog, filters on
the total price including buyer protection, Discord, Telegram, ntfy, RSS and webhook
delivery through a reliable outbox, and a web dashboard.

[Unreleased]: https://github.com/jasp-nerd/vinted-bot/compare/v2.7.3...HEAD
[2.7.3]: https://github.com/jasp-nerd/vinted-bot/compare/v2.7.2...v2.7.3
[2.7.2]: https://github.com/jasp-nerd/vinted-bot/compare/v2.7.1...v2.7.2
[2.7.1]: https://github.com/jasp-nerd/vinted-bot/compare/v2.7.0...v2.7.1
[2.7.0]: https://github.com/jasp-nerd/vinted-bot/compare/v2.6.0...v2.7.0
[2.6.0]: https://github.com/jasp-nerd/vinted-bot/compare/v2.5.1...v2.6.0
[2.5.1]: https://github.com/jasp-nerd/vinted-bot/compare/v2.5.0...v2.5.1
[2.5.0]: https://github.com/jasp-nerd/vinted-bot/compare/v2.4.0...v2.5.0
[2.4.0]: https://github.com/jasp-nerd/vinted-bot/compare/v2.3.0...v2.4.0
[2.3.0]: https://github.com/jasp-nerd/vinted-bot/compare/v2.2.1...v2.3.0
[2.2.1]: https://github.com/jasp-nerd/vinted-bot/compare/v2.2.0...v2.2.1
[2.2.0]: https://github.com/jasp-nerd/vinted-bot/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/jasp-nerd/vinted-bot/compare/v2.0.0...v2.1.0
[2.0.0]: https://github.com/jasp-nerd/vinted-bot/compare/v0.1.0...v2.0.0
[0.1.0]: https://github.com/jasp-nerd/vinted-bot/commits/v0.1.0
