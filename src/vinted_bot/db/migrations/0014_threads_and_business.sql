-- A search can post to its own thread or topic of a place: one Discord webhook or one
-- Telegram group, with Apple finds in the Apple thread and Samsung finds in the Samsung
-- thread. Empty means the place's own thread, if it has one.
ALTER TABLE query_destinations ADD COLUMN thread_id TEXT;

-- Skip listings from sellers Vinted marks as a business (shops, "Pro" accounts).
ALTER TABLE queries ADD COLUMN skip_business_sellers INTEGER NOT NULL DEFAULT 0
    CHECK (skip_business_sellers IN (0, 1));
