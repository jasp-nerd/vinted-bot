-- The optional AI verdict.
--
-- Each search can carry a wish in the buyer's own words, and an AI mode: 'off' (the
-- default), 'annotate' (alert first, add the verdict when it arrives) or 'gate' (hold the
-- alert a few seconds for the verdict, and drop it on "skip"). Photos are a per-search
-- switch because they double the cost.
ALTER TABLE queries ADD COLUMN ai_wish TEXT;
ALTER TABLE queries ADD COLUMN ai_mode TEXT NOT NULL DEFAULT 'off'
    CHECK (ai_mode IN ('off', 'annotate', 'gate'));
ALTER TABLE queries ADD COLUMN ai_photos INTEGER NOT NULL DEFAULT 0 CHECK (ai_photos IN (0, 1));

-- One verdict per listing, wish and model: two searches with the same wish ask the same
-- question once. `cost_usd` is what the provider reported, which the daily budget sums.
-- Not tied to `items`: pruning a listing must not make today's spend look smaller.
CREATE TABLE ai_verdicts (
    id           INTEGER PRIMARY KEY,
    item_id      INTEGER NOT NULL,
    wish_hash    TEXT    NOT NULL,
    model        TEXT    NOT NULL,
    decision     TEXT    NOT NULL CHECK (decision IN ('alert', 'maybe', 'skip')),
    verdict_json TEXT    NOT NULL,
    cost_usd     REAL,
    created_at   INTEGER NOT NULL,
    UNIQUE (item_id, wish_hash, model)
);

CREATE INDEX idx_ai_verdicts_created ON ai_verdicts(created_at);

-- Where a search's find stands with the AI: NULL (not asked), 'pending', 'done' or
-- 'failed', and the verdict once there is one.
ALTER TABLE query_items ADD COLUMN ai_state TEXT
    CHECK (ai_state IN ('pending', 'done', 'failed'));
ALTER TABLE query_items ADD COLUMN ai_verdict_id INTEGER REFERENCES ai_verdicts(id)
    ON DELETE SET NULL;

-- The outbox learns a seventh kind, 'ai_update': the verdict for an alert that already
-- went out, sent as an edit of that message. `reply_to` is the alert it edits and
-- `sent_ref` what the platform called the message it sent (a Telegram or Discord message
-- id), which is what an edit needs.
--
-- Rebuilt rather than altered, because SQLite cannot change a CHECK constraint in place.
-- The runner turns foreign keys off around this file and checks them before committing.
CREATE TABLE outbox_new (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id          INTEGER NOT NULL,
    query_id         INTEGER,
    watch_id         INTEGER REFERENCES watches(id) ON DELETE CASCADE,
    destination_id   INTEGER NOT NULL REFERENCES destinations(id) ON DELETE CASCADE,
    kind             TEXT    NOT NULL DEFAULT 'listing'
                     CHECK (kind IN ('listing', 'price_drop', 'sold', 'reserved', 'removed',
                                     'seller_upload', 'ai_update')),
    previous_price   REAL,
    silent           INTEGER NOT NULL DEFAULT 0 CHECK (silent IN (0, 1)),
    held_until       INTEGER,
    status           TEXT    NOT NULL DEFAULT 'pending'
                     CHECK (status IN ('pending', 'sending', 'sent', 'failed', 'cancelled')),
    attempts         INTEGER NOT NULL DEFAULT 0,
    next_attempt_at  INTEGER NOT NULL,
    lease_expires_at INTEGER,
    last_error       TEXT,
    created_at       INTEGER NOT NULL,
    sent_at          INTEGER,
    reply_to         INTEGER REFERENCES outbox_new(id) ON DELETE CASCADE,
    sent_ref         TEXT
);

INSERT INTO outbox_new (
    id, item_id, query_id, watch_id, destination_id, kind, previous_price, silent,
    held_until, status, attempts, next_attempt_at, lease_expires_at, last_error, created_at,
    sent_at
)
SELECT
    id, item_id, query_id, watch_id, destination_id, kind, previous_price, silent,
    held_until, status, attempts, next_attempt_at, lease_expires_at, last_error, created_at,
    sent_at
FROM outbox;

DROP TABLE outbox;
ALTER TABLE outbox_new RENAME TO outbox;

CREATE INDEX idx_outbox_claim ON outbox(destination_id, status, next_attempt_at);
CREATE UNIQUE INDEX idx_outbox_once ON outbox(item_id, destination_id) WHERE kind = 'listing';
-- One edit per alert: a verdict that arrives twice (a second search, a retry) edits once.
CREATE UNIQUE INDEX idx_outbox_reply ON outbox(reply_to) WHERE kind = 'ai_update';
