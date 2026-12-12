/**
 * BibTeX/biblatex entry types with their required fields, and common field names. Written
 * for this project from the BibTeX and biblatex manuals' field lists (facts, not copied
 * data files); no TeXstudio cwl or LaTeX Workshop package data.
 */

export interface BibType {
    name: string;
    /** Required fields inserted with the entry; null for @string/@comment/@preamble. */
    fields: string[] | null;
    detail?: string;
}

export const BIB_TYPES: BibType[] = [
    { name: "article", fields: ["author", "title", "journal", "year"] },
    { name: "inproceedings", fields: ["author", "title", "booktitle", "year"] },
    { name: "book", fields: ["author", "title", "publisher", "year"] },
    { name: "incollection", fields: ["author", "title", "booktitle", "publisher", "year"] },
    { name: "inbook", fields: ["author", "title", "chapter", "publisher", "year"] },
    { name: "misc", fields: ["author", "title", "howpublished", "year"] },
    { name: "online", fields: ["author", "title", "url", "urldate"], detail: "biblatex" },
    { name: "phdthesis", fields: ["author", "title", "school", "year"] },
    { name: "mastersthesis", fields: ["author", "title", "school", "year"] },
    { name: "thesis", fields: ["author", "title", "type", "institution", "year"], detail: "biblatex" },
    { name: "techreport", fields: ["author", "title", "institution", "year"] },
    { name: "report", fields: ["author", "title", "type", "institution", "year"], detail: "biblatex" },
    { name: "proceedings", fields: ["title", "year"] },
    { name: "unpublished", fields: ["author", "title", "note", "year"] },
    { name: "manual", fields: ["title", "year"] },
    { name: "booklet", fields: ["title"] },
    { name: "dataset", fields: ["author", "title", "year"], detail: "biblatex" },
    { name: "software", fields: ["author", "title", "url", "year"], detail: "biblatex" },
    { name: "string", fields: null },
    { name: "comment", fields: null },
    { name: "preamble", fields: null },
];

export const BIB_FIELDS: string[] = [
    "author", "title", "journal", "journaltitle", "booktitle", "year", "date", "month", "volume", "number", "pages",
    "publisher", "address", "location", "editor", "edition", "series", "chapter", "school", "institution",
    "organization", "howpublished", "type", "note", "doi", "url", "urldate", "eprint", "eprinttype", "archiveprefix",
    "primaryclass", "isbn", "issn", "abstract", "keywords", "language", "subtitle", "shorttitle", "crossref",
];
