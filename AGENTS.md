# Instructions for AI agents

The source of the organisation's GitHub Pages site. Everything here is public: no private repo, person, host or secret.
Read `README.md`; `just q-check` must pass before a change lands. `collect.py` reads public repositories only, plus the
public package registries for download counts (R-2612101738-12dc); never add data from anywhere else. The one
hand-kept file is `site.toml` (R-2612101754-1a3a): groups, pins, order and optional card texts (`code`, bold and
italic only; a text states nothing the tool's repo does not); a tool never needs an entry to be listed.

## Visit counting

Cloudflare Web Analytics, manual snippet (R-2612142101-85dd): no cookies, no tracking of individuals; GitHub Pages
counts no visits itself. `build.py` holds the snippet (`BEACON`, public token) and the only outside hosts allowed
(`ANALYTICS_HOSTS`, also the meta CSP); the footer says what is counted. Another host, script or analytics tool needs
the maintainer's decision.

## Development flow

This repo follows the maintainer's `practices/dev-flow.md`. What runs at each step today is the Atlas model
`docs/architecture/dev-flow/`; update it in the commit that changes a step.

- T0 commit: the prek commit hooks (file checks, gitleaks); run `prek install` once per clone. T1 push: `just q-check`, advisory. T2 landing: `just q-check` on the branch
  merged with `origin/main`, run by the maintainer's ship command, which updates main. T3 after merge: `pages.yml`
  collects public GitHub data, builds and publishes on push to `main` and every two hours. T4 nightly: `nightly.yml`, daily at 03:39 UTC and
  by hand (the build, the hooks on all files, a secret scan of the whole history). A red T3 or T4 blocks a deploy and a
  release tag, never a landing.
- A refusal at commit or landing is fixed at its cause on the branch, then run again. Never `--no-verify` or `SKIP=`,
  never a hand-written push to main; a weakened gate needs a `Gate-change:` line.
- WIP is committed and pushed to the work branch too. An unlanded or WIP branch merges `origin/main` first, then
  continues, and lands only by the dev flow.
- Conformance: dev-flow
