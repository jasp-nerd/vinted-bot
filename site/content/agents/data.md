---
title: Webhook, RSS and health
description: Get vinted-bot's finds into your own code through a signed JSON webhook, an RSS feed per search or the health endpoint.
---
### Webhook

`vinted-bot destination webhook https://example.com/hook` sends a POST for each batch of finds from one search:

```json
{
  "version": 2,
  "search": "nike air max",
  "search_id": 3,
  "items": [
    {
      "id": 9683334896,
      "kind": "listing",
      "title": "Nike Air Max 90",
      "url": "https://www.vinted.fr/items/9683334896-nike-air-max-90",
      "brand": "Nike",
      "size": "42",
      "condition": "Very good",
      "price": "15.00",
      "total_price": "16.45",
      "currency": "EUR",
      "typical_price": "27.50",
      "deal_pct": 40
    }
  ]
}
```

`total_price` is what the buyer pays, with buyer protection. The shape only changes with a new `version`. [Every field is in the configuration docs]({{blob}}/docs/configuration.md#the-webhook-payload).

With a secret set on the place, each request is signed:

```
X-Vinted-Bot-Timestamp: 1792000000
X-Vinted-Bot-Signature: sha256=<hex>
```

The signature is the HMAC-SHA256 of the timestamp, a full stop and the raw body.

### RSS

Each search has a feed at `http://localhost:8000/rss/SEARCH_ID.xml`. When the dashboard has a password, the feed address carries its own key: copy it from the search's page.

### Health

`http://localhost:8000/api/health` returns JSON with `version`, `latest_version`, `update_available` and `how_to_update`.
