-- Sign-in via the institute Keycloak (OIDC), docs/develop/auth.md.
--
-- An account is either local (username + password, dev/test and the emergency admin) or created
-- just in time on the first OIDC sign-in and identified by the provider's `sub` claim. OIDC
-- accounts have no password; their email is optional and informational only (never used to link
-- an OIDC identity to an existing local account).

ALTER TABLE users ADD COLUMN auth_source text NOT NULL DEFAULT 'local'
    CHECK (auth_source IN ('local', 'oidc'));
ALTER TABLE users ADD COLUMN oidc_subject text UNIQUE;
ALTER TABLE users ADD COLUMN email text;
ALTER TABLE users ALTER COLUMN password_hash DROP NOT NULL;

ALTER TABLE users ADD CONSTRAINT users_oidc_subject_matches_source
    CHECK ((auth_source = 'oidc') = (oidc_subject IS NOT NULL));
ALTER TABLE users ADD CONSTRAINT users_local_accounts_have_a_password
    CHECK (auth_source = 'oidc' OR password_hash IS NOT NULL);
