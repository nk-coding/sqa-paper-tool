-- Writing (stream F): explicit bibliography entries and the original text of suggestions.

-- Managed key added explicitly (POST /bib/add without a collection): stays in sqa-refs.bib even
-- when the paper is in no linked collection. Collection-derived keys stay reserved but leave
-- the file when their paper leaves every linked collection.
ALTER TABLE project_bib_keys ADD COLUMN IF NOT EXISTS pinned boolean NOT NULL DEFAULT false;

-- Text the suggestion replaces, as it was when the suggestion was made. Accept applies the
-- edit only if the live text at the anchor still equals it (else the suggestion turns stale);
-- the anchor's own quote is refreshed by every resolve and cannot serve as that guard.
ALTER TABLE suggestions ADD COLUMN IF NOT EXISTS original text NOT NULL DEFAULT '';
