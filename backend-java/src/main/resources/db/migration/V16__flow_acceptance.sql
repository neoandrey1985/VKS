-- v2.22: class of service, stage gates, column policy, ROAM class, sprint-review verdicts.
-- Applied to public and to every team schema (same db/migration set).

ALTER TABLE tasks ADD COLUMN IF NOT EXISTS cos TEXT;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS gates TEXT;
ALTER TABLE boards ADD COLUMN IF NOT EXISTS policy TEXT;
ALTER TABLE risks ADD COLUMN IF NOT EXISTS roam TEXT;

CREATE TABLE IF NOT EXISTS sprint_reviews (
    pk BIGSERIAL PRIMARY KEY,
    rv_id TEXT,
    sprint INTEGER,
    verdict TEXT,
    accepted TEXT,
    note TEXT,
    ord INTEGER
);
