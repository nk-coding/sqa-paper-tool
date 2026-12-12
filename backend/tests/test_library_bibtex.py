"""Guards for BibTeX import mapping and export (no database)."""

from sqa_papers import bibtex
from sqa_papers.identifiers import Identifier

SAMPLE = r"""
@inproceedings{devlin2019bert,
  title = {{BERT}: Pre-training of Deep Bidirectional Transformers for Language Understanding},
  author = {Devlin, Jacob and Chang, Ming-Wei and Lee, Kenton and Toutanova, Kristina},
  booktitle = {NAACL},
  year = {2019},
  doi = {10.18653/v1/N19-1423}
}

@article{jimenez2023swe,
  title = "SWE-bench: Can Language Models Resolve Real-World GitHub Issues?",
  author = {Jimenez, Carlos E. and others},
  journal = {arXiv preprint arXiv:2310.06770},
  year = 2023
}

@misc{vaswani2017,
  title = {Attention Is All You Need},
  author = {Vaswani, Ashish},
  eprint = {1706.03762v7},
  archivePrefix = {arXiv},
  year = {2017}
}

@book{noid,
  title = {Software Testing: A Craftsman's Approach},
  author = {Jorgensen, Paul C.},
  year = {2013}
}
"""


def test_entries_are_parsed_with_lowercase_fields():
    entries = bibtex.parse_entries(SAMPLE)
    assert [e.key for e in entries] == ["devlin2019bert", "jimenez2023swe", "vaswani2017", "noid"]
    assert entries[2].fields["archiveprefix"] == "arXiv"


def test_each_entry_maps_to_its_identifier():
    ids = [bibtex.identifier_for(e.fields) for e in bibtex.parse_entries(SAMPLE)]
    assert ids == [
        Identifier("doi", "10.18653/v1/n19-1423"),
        Identifier("arxiv", "2310.06770"),
        Identifier("arxiv", "1706.03762"),
        None,
    ]


def test_entry_meta_turns_last_first_into_readable_names():
    meta = bibtex.entry_meta(bibtex.parse_entries(SAMPLE)[0])
    assert meta["title"].startswith("BERT: Pre-training")
    assert meta["authors"][0] == {"name": "Jacob Devlin"}
    assert meta["year"] == 2019
    assert meta["venue"] == "NAACL"


def test_others_is_not_an_author():
    meta = bibtex.entry_meta(bibtex.parse_entries(SAMPLE)[1])
    assert meta["authors"] == [{"name": "Carlos E. Jimenez"}]


def test_generated_keys_are_stable_and_unique():
    taken: set[str] = set()
    authors = [{"name": "Ashish Vaswani"}]
    k1 = bibtex.make_key(authors, 2017, "Attention Is All You Need", taken)
    k2 = bibtex.make_key(authors, 2017, "Attention is all you need", taken)
    assert k1 == "vaswani2017attention"
    assert k2 == "vaswani2017attentiona"


def test_exported_bibtex_parses_back_to_the_same_fields():
    entry = bibtex.BibEntry("k1", "article", {"title": "A {B} c", "author": "X, Y", "year": "2020"})
    again = bibtex.parse_entries(bibtex.serialize([entry]))
    assert again[0].key == "k1" and again[0].fields["year"] == "2020"
    assert again[0].fields["title"] == "A {B} c"
