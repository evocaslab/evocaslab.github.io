set quiet

# The gate: build the site and check every page, as CI's build job does
[group('quality')]
q-check:
    python3 build.py --out _site
