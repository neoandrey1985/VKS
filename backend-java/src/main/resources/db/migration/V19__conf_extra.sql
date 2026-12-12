-- Extra conference fields (agenda, password, webinar, schedule, chat, protocol).
-- Applied to public and to every team schema. PI stays on the stream document.
ALTER TABLE meetings ADD COLUMN IF NOT EXISTS extra VARCHAR(16000);
ALTER TABLE conf_rooms ADD COLUMN IF NOT EXISTS extra VARCHAR(16000);
