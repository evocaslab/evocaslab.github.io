# evocaslab.github.io

The root of <https://docs.evocaslab.com/>: one card per public EvoCASLab project (description, status, docs and source
links, a Details dialog and a Share button that sends the project's page), each project's release notes grouped by change type with a link per release and Atom feeds
(`/releases.atom`, `/projects/<name>/releases.atom`), the published schemas, and links back to <https://evocaslab.com>. Each project's own docs are its repo's Pages
site at `https://docs.evocaslab.com/<name>/`. A project's page is `/projects/<name>/` (releases at `#releases`); the
former `/tools/<name>/` redirects there and its `releases.atom` is still served.

## In plain words

Think of this site (`docs.evocaslab.com`) as the front-lobby directory board for EvoCASLab's public
software. Just as a building directory lists every office on one board with a short description and
directions to the right floor, this website gathers every public EvoCASLab project into one place.
Each project gets a clear card showing what it does, its latest release notes, and direct links to
its documentation and source code. Whenever a new public project is added or updated, the directory
refreshes every two hours so anyone can browse everything from a single starting page.

## Layout

- `collect.py`: writes `data.json` from public GitHub data: every public, not archived repo of the organisation (except
  `.github` and this one) with its description, language, topics, Pages docs, latest release or version tag, schema tags
  and recent `feat`/`fix`/`perf` commits. A new public tool appears by itself; nothing is edited by hand.
- `details.py`: the rest of a card. The title is the name in `brand/brand.yaml` (or `branding/brand.yaml`), else the
  README's heading; the same file gives the tagline, mission and vision. The mark is the first of the known logo paths
  (`MARKS` and `ANIMATED_MARKS`). Stars, licence and CI state come from GitHub; downloads from crates.io, PyPI and npm,
  counted only when the registry entry names this repository: a published package is shown with zero downloads too, and
  without a number when the registry's statistics do not answer. The kind (tool, library, app, action) comes from
  `tauri.conf.json`, `dossier.yaml`, the manifests and `action.yml`, else none; the page shows "tool" as "cli".
- `build.py`: builds `_site/` (`index.html`, `projects/<name>/`, `schemas/`, `404.html`, `robots.txt`, `sitemap.xml`,
  `llms.txt`, `.well-known/security.txt`, icons) from that file and checks every page (meta CSP first in `<head>`,
  `rel=canonical`, no script but the analytics beacon and `/vendor/ui.js` and `/search.js` on the front and project
  pages, no inline style, no other third-party resource, outside links open in a new tab, and no mark that could run
  script or load anything). A lockup
  mark is cut to its square tile and an endless animation is served playing once. Standard library only; the project
  cards come from `og_card.py`, so the build needs `uv`. Locally, from the real data:

  ```bash
  GITHUB_TOKEN=$(gh auth token) just dev-build
  ```

  ```bash
  python3 -m http.server -d _site 8000
  ```

- `explainers/<name>.md`, `explainers.py`: one plain-language intro per tool (front matter `name`, `status`, `summary`;
  headings, lists, fenced code, `<https://...>` links). A tool with a project page shows its intro there (`#intro`, an
  "Intro" button on its card); one without (`coming`) gets `/tools/<name>/` and a line under "Coming" on the front page.
- `qr.py`: a small QR encoder (byte mode, error correction L or M, versions 1 to 10, standard library only) that draws
  an SVG. The build writes `qr/<name>.svg` (the canonical URL of a project's page, shown in the Details dialog) and
  `badges/<name>.svg` (name and latest version in the brand colour, offered as a README Markdown snippet). A project
  page has a Follow block beside Share: the Atom feed URL with a copy button and GitHub's release watch. All of it is
  plain HTML and SVG, so it works without script; both folders pass the same SVG check as a tool's mark.
  `test_qr.py` checks the symbol against reference matrices made offline with segno; `test_follow.py` the block.
- `og_card.py`: draws the link preview cards (1200x630): one per project at build time (`og/<name>.png`, its mark,
  name and tagline), and the site card of the other pages, `static/og-card.png` (`just dev-og-card`; commit the
  result). The check asks every indexable page for its Open Graph and X card tags and a description of 100 to 200
  characters, and each project for a card of its own.
- `test_collect.py`, `testdata/`: the rules that must hold (only public repos are read) and fixed data for the gate.
- `justfile`: `just q-check`, the gate before a change lands (tests, a build from the test data, and an offline lychee check of every internal link when `lychee` is installed; no network). The link
  check always runs in `pages.yml`, on every push and pull request.
- `static/search.js`: the Details and Share buttons (the system's share sheet, else a menu that copies the link,
  Markdown or the install command), the release links, search, the starter-pack, kind, language and topic filters and the sort control (`/` focuses, `Esc` clears,
  state in `?q=&starter=&kind=&lang=&tag=&sort=`), and the count of releases a clicked chart bar keeps. The topic
  filter and tags come from each repo's GitHub topics.
- Activity charts (commits and releases) for the last 30 days, 12 weeks or 12 months: `<ui-chart>` from the kit draws them
  (value on hover, focus and tap, arrow keys; a click on a bar lists that period's releases). The period switch is CSS
  only; without script the data table shows. The front page's CSP allows `style` attributes for the drawn SVG.
- `site.toml`: how the cards are grouped, which are pinned and the default order; an unlisted tool goes under
  "Other". `[text]` can replace a tool's GitHub description on its card. `[ask]` holds the questions of "What do you
  want to check?", each linked to the tool that answers it.
- Cards: one badge style (icon, a few characters, the full sentence as tooltip and accessible name), action buttons
  (Docs or README, Source, Install), and marks that replay on click or mouse hover unless motion is reduced.
- `/tools.json` (built): the tools in the page's groups; `evocaslab/.github` renders the organisation profile
  README from it.
- `static/vendor/`: the static layer of [evocaslab/ui](https://github.com/evocaslab/ui) at a pinned tag (tokens, copy button,
  cards, badges with tooltips, filter chips, charts). Without script the page is complete and the controls are hidden.
- `static/`: the stylesheet (system fonts, light and dark, the EvoCASLab colour roles) and the icons, copied from the
  EvoCASLab brand kit (see [evocaslab.com](https://evocaslab.com)).
- `.github/workflows/pages.yml`: builds on every push and pull request; on `main` and every two hours collects the data
  and deploys (Pages source "GitHub Actions"), so a new public repository appears within about two hours.

Schema URLs are `https://schemas.evocaslab.com/<tool>/<format>/<major>.<minor>.json`: a Cloudflare redirect to the file
at the tag `schema/<format>/<major>.<minor>` in the tool's repo. A published URL never changes.

## License

Texts CC BY 4.0; the EvoCASLab name and logo are not licensed. See [LICENSE.md](LICENSE.md).
