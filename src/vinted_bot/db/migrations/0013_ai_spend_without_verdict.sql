-- What AI calls cost when they ended without a verdict: an answer the model got wrong
-- twice is still paid for. The daily budget adds these to the verdicts' own costs, or a
-- model that keeps answering off the schema would spend past the limit unseen.
CREATE TABLE ai_spend_without_verdict (
    id         INTEGER PRIMARY KEY,
    cost_usd   REAL    NOT NULL,
    created_at INTEGER NOT NULL
);

CREATE INDEX idx_ai_spend_without_verdict_created ON ai_spend_without_verdict(created_at);
