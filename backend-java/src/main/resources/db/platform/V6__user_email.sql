-- Self-registration: email is the login for accounts created from the sign-in form.
-- Existing local accounts keep username and may have an empty email.

ALTER TABLE app_users ADD COLUMN IF NOT EXISTS email VARCHAR(254);

CREATE UNIQUE INDEX IF NOT EXISTS app_users_email_lower_uq
    ON app_users (lower(email))
    WHERE email IS NOT NULL AND email <> '';
