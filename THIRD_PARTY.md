# Third-party material

- No third-party code, fonts, images or icons are bundled. The site uses system fonts only and plain SVG written by `build.py`.
- Python standard library only (`csv`, `json`, `html`, `unittest`, `urllib` is not used at run time).
- Screenshots in `docs/screenshots/` are made with Playwright (Apache-2.0) and the system Chrome; Playwright is not a dependency of the site or the tests.
- Colour slots follow a categorical palette checked with the dataviz skill's palette validator (blue #257de0, orange #f47230, aqua #00b894, violet #7a1fa2, brown #8a5a00): PASS with a contrast warning, which direct labels and the table view offset. Earlier 3-colour output is in `tests/palette_check.txt`.
- All figures are facts or estimates published by the sources named in `data/*.csv`. Source pages are linked, not copied. Short quotations are limited to a few words for identification.
