-- The instance's own id (ADR 8, docs/develop/project-archive.md): random, made once, named in the
-- manifest of every project archive this instance exports, so an import can say where an archive came
-- from. Trust in an archive comes from its signature, not from this id.

CREATE TABLE instance_identity (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    id uuid NOT NULL DEFAULT gen_random_uuid(),
    created_at timestamptz NOT NULL DEFAULT now()
);

INSERT INTO instance_identity DEFAULT VALUES;
