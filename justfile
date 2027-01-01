set quiet

# The gate: the tests, then build and check every page from the fixed test data (no network but uv's first download of resvg_py)
[group('quality')]
q-check:
    python3 -B -m unittest -q
    python3 build.py --data testdata/data.json --out _site
    if command -v lychee >/dev/null; then lychee --offline --no-progress --root-dir "$PWD/_site" '_site/**/*.html'; else echo "lychee not installed: the link check runs in pages.yml"; fi

# Open and close the card details in a real browser (uvx playwright install chromium once); not in the gate
[group('quality')]
q-e2e:
    uv run --script e2e_cards.py

# Draw the site card a shared link shows (static/og-card.png); run after the mark or its words change
[group('dev')]
dev-og-card:
    uv run --script og_card.py

# Build the real site from public GitHub data (GITHUB_TOKEN raises the rate limit)
[group('dev')]
dev-build:
    python3 collect.py --out data.json
    python3 build.py --data data.json --out _site
