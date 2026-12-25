# ai-memory-watch

An analyst's work sample: how AI demand is moving the memory market (HBM, server/PC/mobile DRAM, NAND), seen with a China and Shenzhen supply lens. Date of writing: 2026-12-25.

![Report, desktop](docs/screenshots/index-desktop-top.png)

Live: https://dwldw.github.io/ai-memory-watch/

- Korean report: `docs/index.html` · full English version: `docs/en.html` · one-page Chinese summary: `docs/zh.html` (prints to one A4 page)
- Printable one-page Shenzhen market field-check form (Korean and Chinese): `docs/field-check.html`
- Data: `data/*.csv`, verification log: `data/VERIFICATION.md`

## What it argues

The chain "AI technology, product spec, memory demand, supply and price" holds at the server end and pushes back at the consumer end. Contract-price growth has already slowed, spot is falling, NAND is turning before DRAM, and CXMT is the biggest winner on the China side. The report separates **fact**, **estimate** and **my view** in the text, gives three scenarios for 1Q27-2Q27 with triggers and buyer actions, makes five dated predictions that can be scored (`data/predictions.csv`), and has a section on what I could not verify. Read the report for the numbers; each has a source link beside it.

![Contract price chart with hover](docs/screenshots/chart-contract-hover.png)

## Method

- Every number is a row in a CSV with value, unit, period, source name, source URL, publication date, access date (2026-12-25) and a grade: **A** company filing or official document, **B** named research firm or major press, **C** other. Rows I could not open, or could only see in a search snippet, were left out.
- Where sources disagree both are kept (`conflict_group` column; the report has a table).
- A figure I computed (for example the CXMT gross margin) is underlined in the report and is recomputed from the CSV by the validator.
- `python validate.py` prints the counts: numeric rows, claim rows, source pages, and rows per grade.
- 18 randomly drawn rows were re-opened and compared with their pages: `data/VERIFICATION.md`.

## Run

Python 3.11 (tested), standard library only.

```
python build.py      # reads data/*.csv and content/*.html, writes docs/
python validate.py   # fails on a number without a source row, a bad URL, inconsistent dates, or a chart value that differs from the CSV
python -m unittest discover -s tests -v
```

Open `docs/index.html` in a browser, or serve `docs/` with any static server. Paths are relative, so it works under `/<repo>/` on GitHub Pages. `.github/workflows/ci.yml` runs build, validate and the tests; `pages.yml` deploys `docs/`.

Screenshots are made with `python tests/shots.py` (needs Playwright and Chrome; not needed for the site or the tests).

## Files

| Path | Content |
|------|---------|
| `data/prices_contract.csv`, `prices_spot.csv` | TrendForce contract forecasts and reported outcomes, December spot |
| `data/supply_share.csv`, `company_results.csv` | DRAM revenue and share, HBM share, Micron / SK hynix / Samsung results |
| `data/china.csv` | CXMT, YMTC, Longsys, BIWIN |
| `data/demand.csv` | IDC and Counterpoint device forecasts, GPU and robot memory content |
| `data/events.csv` | Export-control events and qualitative claims, each with a source |
| `data/predictions.csv` | Five dated predictions with probability and how each is checked |
| `content/*.html` | Report text; numbers are written as `[[ROW_ID]]` tokens |
| `build.py`, `validate.py`, `tests/` | Generator, validator, tests (14 tests, 12 of them check that broken data is rejected) |

## Design decisions

- Charts are inline SVG drawn from the same rows as the text, with a hover tooltip, keyboard focus, and a "view as table" fallback that lists the source beside each point. No chart library.
- One fixed colour per company (Samsung blue, SK hynix orange, Micron aqua, CXMT violet, BIWIN brown) across all charts, all pairs checked for colour-vision deficiency (`tests/palette_check.txt`). Hatching, not colour alone, separates forecasts from reported outcomes.
- No dual axes. Two measures with different scales are drawn as separate panels.
- System fonts only, light theme; prints cleanly.

## Limits

- Several key figures are forecasts. For 2Q26 and 3Q26 contract prices only the forecasts were verified, not the outcomes.
- The 1Q27 TrendForce numbers are behind a paywall; only its direction is used.
- Samsung's own results page did not load, so its figures come from a press report (grade B).
- Probabilities and buyer actions are my judgement.
- The field-check form is a design; no Shenzhen quotes were collected.
- Not investment advice.

This project was built by directing AI coding agents. Research was done by reading the cited pages; the validator and tests are in the repo.

MIT licence, copyright DWLDW 2026. See `THIRD_PARTY.md`.

## 한국어

AI 수요가 메모리 시장(HBM, 서버·PC·모바일 DRAM, NAND)을 어떻게 움직이는지, 심천·중국 공급 시각으로 본 분석가 작업 샘플입니다. 작성 기준일 2026-12-25.

- 한국어 보고서 `docs/index.html`, 영어 전체판 `docs/en.html`, 중국어 1쪽 요약 `docs/zh.html`, 심천 시장 현장 점검표(인쇄용) `docs/field-check.html`.
- 모든 숫자는 `data/*.csv`의 한 행이며 출처 이름·URL·발행일·열람일·등급(A 공시·공식, B 리서치·주요 언론, C 기타)이 있습니다. 열어보지 못한 숫자는 넣지 않았고, 확인하지 못한 목록은 보고서 11절에 있습니다.
- 실행: `python build.py`, 검증 `python validate.py`, 테스트 `python -m unittest discover -s tests -v`. 표준 라이브러리만 씁니다.
- 무작위로 뽑은 18개 행을 다시 열어 대조한 기록은 `data/VERIFICATION.md`.
- 한계: 2Q26·3Q26 계약가는 전망만 확인했고, TrendForce 1Q27 수치는 유료라 방향만 썼으며, 확률과 구매자 행동은 제 판단입니다. 현장 점검표는 설계이고 실제 심천 호가는 수집하지 않았습니다.
- 이 프로젝트는 AI 코딩 에이전트를 지시하여 만들었습니다. 투자 조언이 아닙니다.
