set quiet

# The gate: the tests, then build and check every page from the fixed test data (no network)
[group('quality')]
q-check:
    python3 -B -m unittest -q
    python3 build.py --data testdata/data.json --out _site

# Build the real site from public GitHub data (GITHUB_TOKEN raises the rate limit)
[group('dev')]
dev-build:
    python3 collect.py --out data.json
    python3 build.py --data data.json --out _site
