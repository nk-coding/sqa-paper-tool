-- ADR 12 §1: citation markers in analysed papers ("[34]", "(Smith et al., 2020)"), one row per marker and
-- reference it names: the printed text, its character offsets in the sentence's text and its boxes on
-- the page (a locator, PDF points, top-left origin). The sentence-level `cites` links in item_links stay
-- as they are. Rows belong to a file version's analysis: they go with its items (cascade), are copied
-- with them to a byte-identical file of another project (ADR 3 §2) and travel in a project archive.

CREATE TABLE item_citations (
    id           bigserial PRIMARY KEY,
    file_id      uuid NOT NULL REFERENCES paper_files (id) ON DELETE CASCADE,
    sentence_id  bigint NOT NULL REFERENCES items (id) ON DELETE CASCADE,
    ref_id       bigint NOT NULL REFERENCES items (id) ON DELETE CASCADE,
    marker       text NOT NULL,
    start_offset integer NOT NULL CHECK (start_offset >= 0),
    end_offset   integer NOT NULL CHECK (end_offset >= start_offset),
    locator      jsonb
);
CREATE INDEX item_citations_sentence_idx ON item_citations (sentence_id);
CREATE INDEX item_citations_ref_idx ON item_citations (ref_id);
CREATE INDEX item_citations_file_idx ON item_citations (file_id);

-- The copy of an analysis to a byte-identical file version (020) now copies the markers too.
CREATE OR REPLACE FUNCTION sqa_copy_file_analysis(src uuid, dst uuid, dst_paper uuid) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE
    n integer;
BEGIN
    DELETE FROM chunks WHERE file_id = dst;
    DELETE FROM items WHERE file_id = dst;
    INSERT INTO items (file_id, paper_id, kind, key, ordinal, label, text, locator, data, section_key)
    SELECT dst, dst_paper, kind, key, ordinal, label, text, locator, data, section_key
      FROM items WHERE file_id = src ORDER BY id;
    GET DIAGNOSTICS n = ROW_COUNT;
    UPDATE items n_ SET parent_id = np.id
      FROM items o JOIN items op ON op.id = o.parent_id JOIN items np ON np.file_id = dst AND np.key = op.key
     WHERE n_.file_id = dst AND o.file_id = src AND o.key = n_.key;
    INSERT INTO item_links (src_id, dst_id, kind)
    SELECT ns.id, nd.id, l.kind
      FROM item_links l
      JOIN items os ON os.id = l.src_id AND os.file_id = src
      JOIN items od ON od.id = l.dst_id
      JOIN items ns ON ns.file_id = dst AND ns.key = os.key
      JOIN items nd ON nd.file_id = dst AND nd.key = od.key
    ON CONFLICT DO NOTHING;
    INSERT INTO item_citations (file_id, sentence_id, ref_id, marker, start_offset, end_offset, locator)
    SELECT dst, ns.id, nr.id, c.marker, c.start_offset, c.end_offset, c.locator
      FROM item_citations c
      JOIN items os ON os.id = c.sentence_id
      JOIN items orf ON orf.id = c.ref_id
      JOIN items ns ON ns.file_id = dst AND ns.key = os.key
      JOIN items nr ON nr.file_id = dst AND nr.key = orf.key
     WHERE c.file_id = src
     ORDER BY c.id;
    INSERT INTO chunks (file_id, paper_id, section_key, text, page_from, page_to, item_ids, embedding)
    SELECT dst, dst_paper, c.section_key, c.text, c.page_from, c.page_to,
           ARRAY(SELECT ni.id FROM unnest(c.item_ids) WITH ORDINALITY u(id, ord)
                   JOIN items oi ON oi.id = u.id JOIN items ni ON ni.file_id = dst AND ni.key = oi.key
                  ORDER BY u.ord),
           c.embedding
      FROM chunks c WHERE c.file_id = src ORDER BY c.id;
    RETURN n;
END $$;

-- ADR 12 §2: papers analysed before this get their markers from a background re-run of GROBID on the
-- stored PDF, once: the current file of every analysed paper with a reference list, a while after the
-- upgrade so the queue's urgent work goes first (ingest/citations.py).
INSERT INTO jobs (kind, payload, run_after)
SELECT 'citations', jsonb_build_object('file_id', f.id), now() + interval '10 minutes'
  FROM papers p JOIN paper_files f ON f.id = p.current_file_id
 WHERE f.status = 'ready'
   AND EXISTS (SELECT 1 FROM items i WHERE i.file_id = f.id AND i.kind = 'reference');
