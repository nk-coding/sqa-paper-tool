# draw.io in the SQA Paper Tool

This directory is the static web app of draw.io (https://github.com/jgraph/drawio), version in
`SQA-DRAWIO-VERSION`, taken unmodified from the release's `draw.war` except for:

- files removed: the Java servlet parts (`WEB-INF`, `META-INF`), cloud-storage and Atlassian,
  Teams and monday.com integrations, viewer bundles, unminified sources, source maps, draw.io's
  service worker, and UI languages other than English and German;
- `js/PreConfig.js` and `js/PostConfig.js` replaced by our own (no external services);
- `index.html`: a Content-Security-Policy `<meta>` added after `<meta charset>`.

draw.io's source code is licensed under the Apache License 2.0 (`LICENSE` beside this file).
Its icon sets and stencil libraries come with jgraph's terms (`img/LICENSE`, `shapes/LICENSE`,
`stencils/LICENSE`: not for use in Atlassian products), its diagram templates under CC BY 4.0
(`templates/LICENSE`); bundled libraries keep their own licences (e.g. `js/libavoid-js/LICENSE`,
LGPL-2.1). draw.io is a registered trademark of draw.io AG / JGraph Ltd; this copy is not
affiliated with or endorsed by them.
