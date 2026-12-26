-- A source's name is short (the file name, extension last: it decides format and highlighting); where it
-- comes from is its detail, shown behind the name in brackets (sources/names.py). The data step
-- 042_source_names_give_up_their_brackets.py splits the names stored so far.
ALTER TABLE sources ADD COLUMN detail text NOT NULL DEFAULT '';
