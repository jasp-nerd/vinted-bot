---
title: Set it up on this computer
description: The steps for a coding agent. Install vinted-bot, connect a place for alerts, add a search and check that it works.
---
You're helping someone who wants a message when a new listing appears on Vinted. Assume they aren't technical: use plain words, ask one question at a time, and run the commands yourself. If you can't run commands on their computer, follow {{base}}/llms.txt and talk them through it instead.

1. **See if it's already there.** `curl -s http://localhost:8000/healthz` answers with `"alive"` when vinted-bot is running. Then skip to step 3.
2. **Install it** with the command for this computer, below. If `vinted-bot` isn't found afterwards, it's in `~/.local/bin`.
3. **Ask where alerts should go.** For a push on their phone, make up a topic that's hard to guess, have them subscribe to it in the free ntfy app, and run `vinted-bot destination ntfy TOPIC` (about 250 messages a day are free). For Discord or Telegram, send them to `http://localhost:8000/alerts` to connect it there.
4. **Ask what they're looking for:** the item, size, country, and the most they'd pay with fees. Or ask for the link of a search they made on Vinted. Test it with `vinted-bot check --url URL`.
5. **Add the search** with `vinted-bot watch URL --name NAME --max-price PRICE`.
6. **Check it.** `vinted-bot status` shows how the search is doing, and the Alerts page has a button that sends a test. The first check sends nothing on purpose; new listings follow from then on.
7. **Tell them** that alerts arrive while this computer is on and awake, and that everything can be changed at `http://localhost:8000`.

Don't:

- ask them to paste a Discord link, a Telegram token or any password into the chat. Those go in the dashboard.
- ask for their Vinted login. vinted-bot never needs it.
- change sleep or power settings, or open the dashboard to other devices, unless they ask.
