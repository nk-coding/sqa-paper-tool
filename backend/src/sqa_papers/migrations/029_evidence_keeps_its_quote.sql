-- Paper evidence keeps the text it was attached to (docs/develop/ingest.md, "Re-analysing a file").
--
-- Item keys are positional (`s:173` = the 173rd sentence a producer found) and a re-analysis of the same
-- PDF may number them differently, so a key alone cannot say which sentence a claim cited once the
-- file's items were replaced. Each row now stores the item's text (`quote`) and locator at attach time;
-- a re-analysis matches the row to the new items by that text (`writing.evidence_follow`). A row whose
-- text is gone is `lost`: its key becomes `lost:<old key>` (an address that names no item, so nothing
-- resolves it to another sentence) and it stays pinned to the stored quote and locator.
ALTER TABLE claim_evidence
    ADD COLUMN quote   text,
    ADD COLUMN locator jsonb,
    ADD COLUMN state   text NOT NULL DEFAULT 'current' CHECK (state IN ('current', 'lost'));

ALTER TABLE claim_evidence
    ADD CONSTRAINT claim_evidence_lost_key CHECK ((state = 'lost') = (item_key LIKE 'lost:%'));

-- Backfill while every key still names the sentence it was attached to (nothing re-analyses a file
-- before this release): the item the row names on its own file version.
UPDATE claim_evidence e SET quote = i.text, locator = i.locator
  FROM items i
 WHERE i.file_id = e.file_id AND i.key = e.item_key AND e.quote IS NULL;

-- A row whose key no longer resolves: the checker's decisive item, when it is this row's item (it
-- stores the quote, page and rects of the single best item of a claim).
UPDATE claim_evidence e
   SET quote = c.check_result->'decisive'->>'quote',
       locator = jsonb_build_object('page', c.check_result->'decisive'->'page',
                                    'rects', coalesce(c.check_result->'decisive'->'rects', '[]'::jsonb))
  FROM claims c
 WHERE c.id = e.claim_id AND e.quote IS NULL
   AND c.check_result->'decisive'->>'paper_id' = e.paper_id::text
   AND c.check_result->'decisive'->>'item_key' = e.item_key
   AND coalesce(c.check_result->'decisive'->>'quote', '') <> '';
