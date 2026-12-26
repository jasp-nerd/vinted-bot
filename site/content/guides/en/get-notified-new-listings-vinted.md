---
title: "How to get notified when a new item is listed on Vinted, and be first"
description: "How to get notified when someone uploads on Vinted: saved searches, following sellers, and free alerts on Discord, Telegram or your phone, and how to be first."
slug: get-notified-new-listings-vinted
key: get-notified
seo_title: "How to get notified when a new item is listed on Vinted"
date: 2026-10-30
updated: 2026-12-26
keywords:
  - how to get notifications when someone uploads on vinted
  - how to get vinted alerts
  - vinted alerts for new items
  - vinted alert app
  - vinted notification new item
  - vinted email alerts
  - how to be first on vinted
  - why are vinted items sold so fast
faq:
  - q: "How do I get notifications when someone uploads on Vinted?"
    a: "For one seller, follow them and Vinted notifies you when they upload. For a search, save it in the app, but those alerts are often late or missing. For dependable alerts, use an external tool such as vinted-bot, which checks your search every few seconds and messages you."
  - q: "Can I get Vinted alerts by email?"
    a: "Vinted doesn't offer saved-search emails you can count on. vinted-bot can send alerts by email: type your address, pick your provider and paste an app password. Most people find Discord or Telegram quicker to glance at, though."
  - q: "Is there a Vinted alert app?"
    a: "There are paid alert apps, typically a few euros a month. A free alternative is to run vinted-bot on a computer and get its alerts in Telegram or Discord on your phone."
  - q: "How fast are Vinted alerts?"
    a: "Vinted adds listings to its search about 15 to 30 seconds after upload, so any alert, official or not, comes after that. vinted-bot checks every 5 seconds by default, so you typically hear 15 to 35 seconds after a listing goes up."
  - q: "Why are Vinted items sold so fast?"
    a: "Underpriced listings in popular categories are watched by many people with alerts, and some resellers use autobuy bots that check out within seconds of a listing appearing in search. In less contested categories, items don't usually go that fast."
  - q: "Why does newest first show old items on Vinted?"
    a: "Bumped (promoted) listings and relisted items appear among new ones. Several users also reported in 2026 that newest first sometimes showed older items. Alert tools that compare listing ids can tell new listings from old ones."
---

There are three ways to get notified when a new item is listed on Vinted: save the search in the Vinted app, follow the sellers you like, or use an alert tool that checks your search and messages you. The first two are built in and free but limited. The third is the only one that works reliably for a search, and it can be free too.

Here's how each one works, step by step, and when to use which.

## Option A: a saved search in the Vinted app

This is the built-in way, and it's worth setting up even if you use something else, because it keeps your search one tap away.

1. Search for what you want in the app or on the website.
2. Add your filters: category, size, brand, condition, colour, price.
3. Tap the button to save the search, just above the results.
4. In the app, go to your profile, Settings, Notifications, and make sure notifications for new items and saved searches are on.
5. On your phone, allow notifications for Vinted and take it out of any battery saving or notification summary.

The catch: plenty of users report getting these notifications late, in batches, or not at all, even with everything switched on. Vinted's price filter also works on the asking price, not the price you pay with buyer protection. If yours have gone quiet, our guide on [saved search notifications not working](/guides/vinted-saved-search-notifications-not-working/) walks through every setting and the 2026 changes to saved searches.

## Option B: follow a seller

If the things you want come from a handful of sellers (a vintage shop that lists every Sunday, a parent who sells your child's size, a collector clearing out), follow them. Open their profile and tap Follow. Vinted notifies you when they upload, and users generally find these notifications more dependable than saved-search alerts.

It only covers people you already know about, though. It won't help you find the next good seller.

## Option C: an alert tool that checks your search

An alert tool, often called a Vinted bot or monitor, loads your search's newest results on a schedule and sends you anything it hasn't seen before. You decide where the messages go: a Discord channel, a Telegram chat, a push notification on your phone, email.

Paid services do this from their own servers for roughly €5 to €30 a month (as of October 2026). vinted-bot does it for free from your own computer. Setting it up looks like this:

1. Install it with the one-line command from the homepage. The dashboard opens in your browser.
2. Paste your Vinted search link, or build the search in the dashboard with Vinted's categories, brands and sizes.
3. Set the price limit as the total you'll pay (buyer protection included), plus any words a title must have or must not have.
4. Pick where alerts go. Telegram and Discord come first in the app, and each has its own guide: [Telegram](/guides/vinted-telegram-alerts/), [Discord](/guides/vinted-discord-alerts-webhook/). The ntfy phone app, email and webhooks are under More options.
5. Press Send a test, check it arrives, and you're done.

Each alert shows the photos, the total price, size, condition, brand, the seller's rating and buttons to buy, message the seller or open the listing. The first check of a new search stays quiet, so you only hear about listings that appear after you added it.

{{install}}

## Which one should you use?

| | Saved search (Vinted) | Follow a seller | Free alert tool (vinted-bot) | Paid alert service |
|---|---|---|---|---|
| Cost | Free | Free | Free | About €5 to €30 a month |
| Reliability | Often late or missing | Generally fine | Checks every 5 seconds, tells you if it stops | Depends on the service |
| Price filter includes fees | No | Not applicable | Yes | Varies |
| Words to exclude | No | No | Yes | Varies |
| Needs a computer left on | No | No | Yes | No |

Roughly: follow the sellers you trust, keep the saved search for browsing, and put the searches you really care about into an alert tool. If you have nothing that stays switched on and don't want to install anything, a paid service is the fair choice. We compare both sides in [free vs paid Vinted bots](/guides/free-vs-paid-vinted-bots/).

## Getting more out of your alerts

### Write the search for alerts, not browsing

A search you browse can be broad, because you skim. A search that pings your phone should be tight. Include your size, the condition you'll accept and a realistic total price. If you get alerts you don't want, add the word that keeps showing up to the "skip" list rather than switching the search off.

### Use "this or that" instead of five searches

"Levi's 501 or 505" can be one search: in vinted-bot, a required word can have alternatives, written `501|505`. Fewer searches means fewer requests to Vinted and less chance of being slowed down.

### Cover more than one country

Each Vinted country site shows a slightly different mix of sellers. One search in vinted-bot can watch several sites, and a listing seen on two of them is only announced once.

### Set quiet hours

If an alert at 3am isn't worth waking up for, quiet hours hold alerts until morning, send them without sound, or drop them. You choose per search.

## Why no alert is instant

Vinted adds new uploads to its search about 15 to 30 seconds after they're posted. Every alert, Vinted's own and every third-party tool, can only fire after that. Vinted also serves each search from a cache it refreshes every two minutes, so a tool that simply reloads the search can be up to two minutes behind. vinted-bot skips that cache and checks every 5 seconds, so its alerts usually arrive 15 to 35 seconds after the upload. A tool advertising "zero delay" is measuring from the moment the listing showed up in search, not from the upload.

## Why you're rarely first

Even with fast alerts, some listings are gone before you open them. Apart from the delay above, there are three reasons:

- **Some buyers aren't human.** In categories with easy resale value (consoles, phones, certain brands, trading cards), some resellers run autobuy bots that start checkout within seconds of a listing appearing in search.
- **Newest first isn't strictly newest.** Listings that sellers pay to bump show up among the new ones, and relisted items look new because they technically are. vinted-bot skips bumped listings and compares listing ids, so old items aren't announced as new.
- **Your search is too broad.** "Nike" sorted by newest first changes every few seconds. You'll never spot the one listing that matters.

## How to be first more often

- **Save your payment method and address in Vinted beforehand.** Once the alert arrives, the race is about seconds.
- **Use the Buy button in the alert.** It goes straight to checkout. If you message the seller first, someone else may buy while you wait.
- **Give your most important searches a sound** and keep the others silent, so you react to the right ones.
- **Search common misspellings separately** ("carhart", "ralph loren"). Fewer people watch those.
- **Know when sellers list.** It varies by category and country. vinted-bot's stats page shows finds per day and the busiest hours for your searches.

Against autobuy on underpriced electronics, an alert gives you a chance, not a win. You'll do better in niches you know, sizes others skip, or collectibles where knowing the item matters more than speed. If you're a collector, a size hunter or a parent watching for a particular bundle, you're mostly competing with ordinary shoppers, and hearing within seconds puts you ahead of nearly all of them.
