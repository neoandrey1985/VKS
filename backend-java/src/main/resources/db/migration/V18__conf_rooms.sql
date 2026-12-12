-- Conferences section: policy on ritual rooms, saved/instant rooms, entry preferences.
-- PI stays on the stream document. Each team's rows live in that team's schema.
ALTER TABLE meetings ADD COLUMN IF NOT EXISTS allow_rec BOOLEAN;
ALTER TABLE meetings ADD COLUMN IF NOT EXISTS rec_share BOOLEAN;
ALTER TABLE meetings ADD COLUMN IF NOT EXISTS wait_host BOOLEAN;

CREATE TABLE IF NOT EXISTS conf_rooms (
    id        VARCHAR(40) PRIMARY KEY,
    title     VARCHAR(200) NOT NULL,
    mode      VARCHAR(16)  NOT NULL,
    host      VARCHAR(255),
    sprint    INT,
    allow_rec BOOLEAN,
    rec_share BOOLEAN,
    wait_host BOOLEAN,
    exp       BIGINT,
    rec       VARCHAR(16000),
    ord       INT
);

CREATE TABLE IF NOT EXISTS conf_prefs (
    id   INT PRIMARY KEY,
    data VARCHAR(4000)
);
