# Profile builder

`build.py` turns `profile.json` and live GitHub data into `README.md` and the SVG panels in `assets/`.

    pip install fonttools brotli
    GITHUB_TOKEN=$(gh auth token) python scripts/build.py

- Edit text, tech badges, socials and language rules in `profile.json`. Don't edit `README.md` or `assets/` by hand; they are regenerated.
- `.github/workflows/update-profile.yml` rebuilds daily and on every push that touches the config or scripts.
- `fonts/` holds Inter (SIL OFL 1.1); each SVG embeds only the glyphs it uses.
- `icons/` holds technology logos from Devicon (MIT).
- The hero landscape is procedural (`scene.py`), seeded so builds are reproducible.
