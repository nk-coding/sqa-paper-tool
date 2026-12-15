"""Guard (ADR 3 §2): a value written into sqa-refs.bib (title, authors, an imported entry's fields)
can never close its field and add fields or entries of its own: values are brace-balanced, keys,
entry types and field names lose what could end them."""

from sqa_papers.bibtex import BibEntry, balanced, parse_entries, serialize


def test_a_hostile_title_stays_inside_its_braces():
    text = serialize(
        [
            BibEntry(
                "smith2020}, evil = {x",
                "article}{",
                {"title": "x}, note = {\\input{/etc/passwd}", "author": 'M{\\"u}ller, A}}}', "year": "2020"},
            )
        ]
    )
    entries = parse_entries(text)
    assert len(entries) == 1
    (entry,) = entries
    assert set(entry.fields) == {"title", "author", "year"}
    assert entry.key == "smith2020evilx" and entry.type == "article"


def test_balanced_values_keep_legitimate_braces():
    assert balanced("The {BERT} model") == "The {BERT} model"
    assert balanced('M{\\"u}ller') == 'M{\\"u}ller'
    assert balanced("a}b{c") == "ab{c}"
    assert balanced("}}{{") == "{{}}"
