`ui.js`, `ui.css`, `tokens.css`, `parts.js`, `parts.css`, `chart.js` and `chart.css` are the framework-free static layer of
[evocaslab/ui](https://github.com/evocaslab/ui/blob/main/docs/static-layer.md) (MIT), copied unchanged from tag
`v0.69.1`. `test_collect.py` checks their sha256 against that tag's `src/static/manifest.json`; update both together.

`layout.css` is the shared layout of the docs sites from the same library, copied from the commit its header names (the
header is added to the file). `test_collect.py` checks its sha256 too.
