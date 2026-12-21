-- How a build's PDF cites each key: {"smith20": "[10]"} (builds/cite_labels.py), so that a paper shown
-- beside the manuscript carries the citation the reader sees in the PDF. NULL: a build from before this
-- column; its target is built once more when the project is next opened (builds/auto.py).
ALTER TABLE project_builds ADD COLUMN cite_labels jsonb;
