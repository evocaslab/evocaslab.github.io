# evocaslab.github.io

The root of <https://docs.evocaslab.com/>: one card per public EvoCASLab tool (description, status, docs and source
links), the published schemas, and links back to <https://evocaslab.com>. Each tool's own docs are its repo's Pages
site at `https://docs.evocaslab.com/<tool>/`.

## Layout

- `collect.py`: writes `data.json` from public GitHub data: every public, not archived repo of the organisation (except
  `.github` and this one) with its description, topics, Pages docs, latest release or version tag, schema tags and
  recent `feat`/`fix`/`perf` commits. A new public tool appears by itself; nothing is edited by hand.
- `build.py`: builds `_site/` (`index.html`, `schemas/`, `404.html`, `robots.txt`, `sitemap.xml`, `llms.txt`,
  `.well-known/security.txt`, icons) from that file and checks every page (meta CSP first in `<head>`,
  `rel=canonical`, no inline script or style, no third-party resource). Standard library only. Locally, from the real
  data:

  ```bash
  GITHUB_TOKEN=$(gh auth token) just dev-build
  ```

  ```bash
  python3 -m http.server -d _site 8000
  ```

- `test_collect.py`, `testdata/`: the rules that must hold (only public repos are read) and fixed data for the gate.
- `justfile`: `just q-check`, the gate before a change lands (tests and a build from the test data, no network).
- `static/`: the stylesheet (system fonts, light and dark, the EvoCASLab colour roles) and the icons, copied from the
  brand kit of [evocaslab/site](https://evocaslab.com).
- `.github/workflows/pages.yml`: builds on every push and pull request; on `main` and every six hours collects the data
  and deploys (Pages source "GitHub Actions").

Schema URLs are `https://schemas.evocaslab.com/<tool>/<format>/<major>.<minor>.json`: a Cloudflare redirect to the file
at the tag `schema/<format>/<major>.<minor>` in the tool's repo. A published URL never changes.

## License

Texts CC BY 4.0; the EvoCASLab name and logo are not licensed. See [LICENSE.md](LICENSE.md).
