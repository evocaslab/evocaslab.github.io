# evocaslab.github.io

The root of <https://docs.evocaslab.com/>: one card per public EvoCASLab tool (description, status, docs and source
links), the published schemas, and links back to <https://evocaslab.com>. Each tool's own docs are its repo's Pages
site at `https://docs.evocaslab.com/<tool>/`.

## Layout

- `tools.json`, `schemas.json`: the data. Generated in the HQ repo from the public registry entries; never edit them
  by hand. Refresh in `~/dev/hq`:

  ```bash
  just docs-site-tools write repos/evocaslab/evocaslab.github.io
  ```

- `build.py`: builds `_site/` (`index.html`, `schemas/`, `404.html`, `robots.txt`, `sitemap.xml`, `llms.txt`,
  `.well-known/security.txt`, icons) and checks every page (meta CSP first in `<head>`, `rel=canonical`, no inline
  script or style, no third-party resource). Standard library only. Locally:

  ```bash
  python3 build.py && python3 -m http.server -d _site 8000
  ```

- `justfile`: `just q-check`, the gate before a change lands (the build above, as CI runs it).
- `static/`: the stylesheet (system fonts, light and dark, the EvoCASLab colour roles) and the icons, copied from the
  brand kit of [evocaslab/site](https://evocaslab.com).
- `.github/workflows/pages.yml`: builds on every push and pull request, deploys from `main` (Pages source "GitHub
  Actions").

Schema URLs are `https://schemas.evocaslab.com/<tool>/<format>/<major>.<minor>.json`: a Cloudflare redirect to the file
at the tag `schema/<format>/<major>.<minor>` in the tool's repo. A published URL never changes.

## License

Texts CC BY 4.0; the EvoCASLab name and logo are not licensed. See [LICENSE.md](LICENSE.md).
