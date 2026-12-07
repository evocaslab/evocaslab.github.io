# Instructions for AI agents

The source of the organisation's GitHub Pages site. Everything here is public: no private repo, person, host or secret.
Read `README.md`; `python3 build.py --out _site` must pass before a change lands.

## Development flow

This repo follows the maintainer's `dev-flow.md` practice. What runs at each step today is the Atlas model
`docs/architecture/dev-flow/`; update it in the commit that changes a step.

- T0 commit: none (no commit hooks). T1 push: `just q-check`, advisory. T2 landing: `just q-check` on the branch
  merged with `origin/main`, run by the maintainer's ship command, which updates main. T3 after merge: `pages.yml`
  builds and publishes on push to `main`. T4 nightly: none. A red T3 or T4 blocks a deploy and a release tag, never a
  landing.
- A refusal at commit or landing is fixed at its cause on the branch, then run again. Never `--no-verify` or `SKIP=`,
  never a hand-written push to main; a weakened gate needs a `Gate-change:` line.
- WIP is committed and pushed to the work branch too. An unlanded or WIP branch merges `origin/main` first, then
  continues, and lands only by the dev flow.
- Conformance: dev-flow
