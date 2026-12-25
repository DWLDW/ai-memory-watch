#!/usr/bin/env python3
"""Validator for ai-memory-watch. Standard library only.

Fails (exit 1) if:
  - a data row lacks a source name, URL, publication date, access date or grade;
  - a URL is malformed, a date is not ISO or dates are inconsistent;
  - a number in a chart (docs/data/chart_manifest.json) has no source row, or differs from the CSV;
  - a figure in a built page (class="fig") has no source link, or links to a URL that differs from its CSV row;
  - a prediction lacks probability, due date or resolution rule.

Usage: python validate.py [project_root]
"""
import csv, json, math, re, sys
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

REPORT_DATE = date(2026, 12, 25)
VALUE_FILES = ["prices_contract", "prices_spot", "supply_share", "company_results", "china", "demand"]
VALUE_COLS = ["id","topic","metric","entity","value","value_low","value_high","unit","period","kind",
              "source_name","source_url","pub_date","access_date","grade","conflict_group","note"]
EVENT_COLS = ["id","date","topic","claim","kind","source_name","source_url","pub_date","access_date","grade","note"]
PRED_COLS = ["id","made_on","due","statement","probability","resolution_source","resolution_rule","basis_rows","status","outcome"]
KINDS = {"fact", "estimate", "forecast", "actual-reported"}
ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def parse_date(s):
    if not s or not ISO.match(s):
        return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        r = csv.DictReader(f)
        return r.fieldnames or [], list(r)


def check_url(u):
    p = urlparse(u or "")
    return p.scheme in ("http", "https") and "." in (p.netloc or "") and " " not in u


def check_source(r, where, errs):
    for k in ("source_name", "source_url", "pub_date", "access_date", "grade"):
        if not (r.get(k) or "").strip():
            errs.append(f"{where}: missing {k}")
    if r.get("source_url") and not check_url(r["source_url"]):
        errs.append(f"{where}: malformed URL {r['source_url']!r}")
    if r.get("grade") and r["grade"] not in ("A", "B", "C"):
        errs.append(f"{where}: grade must be A, B or C, got {r['grade']!r}")
    pd, ad = parse_date(r.get("pub_date")), parse_date(r.get("access_date"))
    if r.get("pub_date") and pd is None:
        errs.append(f"{where}: pub_date not ISO {r['pub_date']!r}")
    if r.get("access_date") and ad is None:
        errs.append(f"{where}: access_date not ISO {r['access_date']!r}")
    if pd and ad and pd > ad:
        errs.append(f"{where}: pub_date {pd} is after access_date {ad}")
    if ad and ad > REPORT_DATE:
        errs.append(f"{where}: access_date {ad} is after the report date {REPORT_DATE}")


def num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def load_rows(root, errs):
    rows = {}
    d = Path(root) / "data"
    for name in VALUE_FILES:
        p = d / f"{name}.csv"
        if not p.exists():
            errs.append(f"missing data file {p.name}")
            continue
        cols, data = read_csv(p)
        if cols != VALUE_COLS:
            errs.append(f"{p.name}: columns differ from schema")
        for i, r in enumerate(data, 2):
            w = f"{p.name}:{i} {r.get('id')}"
            rid = r.get("id", "")
            if not rid:
                errs.append(f"{w}: empty id"); continue
            if rid in rows:
                errs.append(f"{w}: duplicate id")
            rows[rid] = r
            for k in ("metric", "entity", "unit", "period", "kind"):
                if not (r.get(k) or "").strip():
                    errs.append(f"{w}: missing {k}")
            if r.get("kind") not in KINDS:
                errs.append(f"{w}: kind {r.get('kind')!r} not in {sorted(KINDS)}")
            v, lo, hi = num(r.get("value")), num(r.get("value_low")), num(r.get("value_high"))
            if v is None or not math.isfinite(v):
                errs.append(f"{w}: value is not a number")
            else:
                if lo is not None and hi is not None and not (lo - 1e-9 <= v <= hi + 1e-9):
                    errs.append(f"{w}: value {v} outside [{lo}, {hi}]")
                if (lo is None) != (hi is None) and r.get("value_low") + r.get("value_high") != "":
                    # one-sided bounds are allowed only through note; keep both or none
                    errs.append(f"{w}: give both value_low and value_high or neither")
            check_source(r, w, errs)
            # a dated period (ISO) cannot be later than the publication date
            pdte, pub = parse_date(r.get("period")), parse_date(r.get("pub_date"))
            if pdte and pub and pdte > pub:
                errs.append(f"{w}: period {pdte} later than publication {pub}")
    # conflict groups must contain at least two rows
    groups = {}
    for r in rows.values():
        if r.get("conflict_group"):
            groups.setdefault(r["conflict_group"], []).append(r["id"])
    for g, ids in groups.items():
        if len(ids) < 2:
            errs.append(f"conflict_group {g!r} has a single row")
    # events
    p = d / "events.csv"
    ev = {}
    if p.exists():
        cols, data = read_csv(p)
        if cols != EVENT_COLS:
            errs.append("events.csv: columns differ from schema")
        for i, r in enumerate(data, 2):
            w = f"events.csv:{i} {r.get('id')}"
            if r["id"] in rows or r["id"] in ev:
                errs.append(f"{w}: duplicate id")
            ev[r["id"]] = r
            if not (r.get("claim") or "").strip():
                errs.append(f"{w}: empty claim")
            if parse_date(r.get("date")) is None:
                errs.append(f"{w}: date not ISO")
            check_source(r, w, errs)
    else:
        errs.append("missing events.csv")
    return rows, ev


def check_predictions(root, rows, ev, errs):
    p = Path(root) / "data" / "predictions.csv"
    if not p.exists():
        errs.append("missing predictions.csv"); return 0
    cols, data = read_csv(p)
    if cols != PRED_COLS:
        errs.append("predictions.csv: columns differ from schema")
    if len(data) < 5:
        errs.append(f"predictions.csv: need at least 5 predictions, found {len(data)}")
    for r in data:
        w = f"predictions.csv {r.get('id')}"
        pr = num(r.get("probability"))
        if pr is None or not (0 < pr < 1):
            errs.append(f"{w}: probability must be strictly between 0 and 1")
        mo, du = parse_date(r.get("made_on")), parse_date(r.get("due"))
        if not mo or not du:
            errs.append(f"{w}: made_on/due must be ISO dates")
        else:
            if du <= mo:
                errs.append(f"{w}: due is not after made_on")
            if mo > REPORT_DATE:
                errs.append(f"{w}: made_on after report date")
        for k in ("statement", "resolution_source", "resolution_rule"):
            if not (r.get(k) or "").strip():
                errs.append(f"{w}: missing {k}")
        for b in (r.get("basis_rows") or "").split(";"):
            if b and b not in rows and b not in ev:
                errs.append(f"{w}: basis row {b!r} does not exist")
    return len(data)


def derive(formula, vals):
    if formula == "cumprod_mid":
        out = 1.0
        for v in vals:
            out *= 1 + v / 100.0
        return out
    if formula == "100_minus_sum":
        return 100.0 - sum(vals)
    if formula == "margin_from_cost":      # [revenue, cost]
        return (vals[0] - vals[1]) / vals[0] * 100.0
    if formula == "ratio_pct":             # [numerator, denominator]
        return vals[0] / vals[1] * 100.0
    if formula == "ratio":
        return vals[0] / vals[1]
    if formula == "over_pct":              # [a, b] -> (a/b - 1) * 100
        return (vals[0] / vals[1] - 1) * 100.0
    if formula == "diff":
        return vals[0] - vals[1]
    raise ValueError(formula)


def row_value(rows, ref):
    """ref is 'ID', 'ID:hi' or 'ID:lo'."""
    rid, _, part = ref.partition(":")
    r = rows[rid]
    key = {"": "value", "hi": "value_high", "lo": "value_low"}[part]
    return num(r[key])


def check_point(w, pt, rows, errs):
    ids = pt.get("rows") or []
    if not ids:
        errs.append(f"{w}: no source row"); return
    missing = [i for i in ids if i.partition(":")[0] not in rows]
    if missing:
        errs.append(f"{w}: unknown rows {missing}"); return
    vals = [row_value(rows, i) for i in ids]
    if any(v is None for v in vals):
        errs.append(f"{w}: a cited row has no such numeric field"); return
    if pt.get("formula"):
        try:
            exp = derive(pt["formula"], vals)
        except Exception as e:  # noqa
            errs.append(f"{w}: bad formula {e}"); return
    else:
        if len(ids) != 1:
            errs.append(f"{w}: direct point must cite one row"); return
        exp = vals[0]
    if abs(exp - pt["value"]) > 1e-6 * max(1, abs(exp)) + 1e-6:
        errs.append(f"{w}: shown value {pt['value']} != CSV-derived {exp}")


def check_manifest(root, rows, errs):
    p = Path(root) / "docs" / "data" / "chart_manifest.json"
    if not p.exists():
        errs.append("docs/data/chart_manifest.json missing (run python build.py)"); return 0
    man = json.loads(p.read_text(encoding="utf-8"))
    n = 0
    for cid, ch in man["charts"].items():
        if not ch["points"]:
            errs.append(f"chart {cid}: no points")
        for pt in ch["points"]:
            n += 1
            check_point(f"chart {cid} point {pt.get('label')!r}", pt, rows, errs)
    for c in man.get("calcs", []):
        n += 1
        check_point(f"calc {c.get('name')!r}", c, rows, errs)
    return n


FIG = re.compile(r'<span class="fig" data-row="([^"]+)"[^>]*>(.*?)</span>', re.S)
HREF = re.compile(r'<a class="src[^"]*"[^>]*href="([^"]+)"')


def check_pages(root, rows, ev, errs):
    docs = Path(root) / "docs"
    pages = sorted(docs.glob("*.html"))
    if not pages:
        errs.append("no built pages in docs/ (run python build.py)")
    total = 0
    for pg in pages:
        t = pg.read_text(encoding="utf-8")
        for m in FIG.finditer(t):
            total += 1
            rid, inner = m.group(1), m.group(2)
            w = f"{pg.name} fig {rid}"
            allrows = {**rows, **ev}
            if rid not in allrows:
                errs.append(f"{w}: unknown row"); continue
            h = HREF.search(inner)
            if not h:
                errs.append(f"{w}: no source link beside the figure"); continue
            import html as _h
            if _h.unescape(h.group(1)) != allrows[rid]["source_url"]:
                errs.append(f"{w}: link differs from CSV source_url")
        for m in re.finditer(r'data-rows="([^"]*)"', t):
            for rid in m.group(1).split(";"):
                if rid and rid not in rows and rid not in ev:
                    errs.append(f"{pg.name}: chart mark cites unknown row {rid}")
        # chart marks must carry a row
        for m in re.finditer(r'<(?:rect|circle|path|line)[^>]*class="mark"[^>]*>', t):
            if 'data-rows="' not in m.group(0) or 'data-rows=""' in m.group(0):
                errs.append(f"{pg.name}: chart mark without data-rows")
    return total


def validate(root):
    errs = []
    rows, ev = load_rows(root, errs)
    npred = check_predictions(root, rows, ev, errs)
    npts = check_manifest(root, rows, errs)
    nfig = check_pages(root, rows, ev, errs)
    allr = list(rows.values()) + list(ev.values())
    stats = {"rows": len(rows), "events": len(ev), "predictions": npred, "chart_points": npts, "page_figures": nfig,
             "grade_A": sum(r["grade"] == "A" for r in allr), "grade_B": sum(r["grade"] == "B" for r in allr),
             "grade_C": sum(r["grade"] == "C" for r in allr), "source_pages": len({r["source_url"] for r in allr})}
    return errs, stats


def main():
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
    errs, st = validate(root)
    print("checked:", ", ".join(f"{k}={v}" for k, v in st.items()))
    if errs:
        print(f"FAIL: {len(errs)} problem(s)")
        for e in errs:
            print(" -", e)
        sys.exit(1)
    print("OK: every number has a source row; URLs and dates are consistent")


if __name__ == "__main__":
    main()
