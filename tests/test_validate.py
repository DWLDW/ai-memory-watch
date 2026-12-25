import csv, json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import validate  # noqa: E402


def clone():
    tmp = Path(tempfile.mkdtemp())
    shutil.copytree(ROOT / "data", tmp / "data")
    shutil.copytree(ROOT / "docs", tmp / "docs", ignore=shutil.ignore_patterns("screenshots"))
    return tmp


def edit_csv(path, fn):
    with open(path, newline="", encoding="utf-8") as f:
        r = csv.DictReader(f)
        cols, rows = r.fieldnames, list(r)
    fn(rows)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


class RealProject(unittest.TestCase):
    def test_build_then_validate_passes(self):
        subprocess.run([sys.executable, str(ROOT / "build.py")], check=True, capture_output=True)
        errs, stats = validate.validate(ROOT)
        self.assertEqual(errs, [])
        self.assertGreaterEqual(stats["rows"], 100)
        self.assertGreaterEqual(stats["predictions"], 5)
        self.assertGreater(stats["chart_points"], 50)
        self.assertGreater(stats["page_figures"], 200)

    def test_every_row_has_open_source_fields(self):
        rows, ev = validate.load_rows(ROOT, [])
        for r in list(rows.values()) + list(ev.values()):
            self.assertTrue(r["source_url"].startswith("http"))
            self.assertEqual(r["access_date"], "2026-12-25")


class Negative(unittest.TestCase):
    def setUp(self):
        self.tmp = clone()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def errs(self):
        return validate.validate(self.tmp)[0]

    def test_missing_source_url_fails(self):
        def f(rows): rows[0]["source_url"] = ""
        edit_csv(self.tmp / "data" / "prices_contract.csv", f)
        self.assertTrue(any("missing source_url" in e for e in self.errs()))

    def test_malformed_url_fails(self):
        def f(rows): rows[1]["source_url"] = "htp:/not a url"
        edit_csv(self.tmp / "data" / "china.csv", f)
        self.assertTrue(any("malformed URL" in e for e in self.errs()))

    def test_pub_after_access_fails(self):
        def f(rows): rows[2]["pub_date"] = "2027-01-02"
        edit_csv(self.tmp / "data" / "demand.csv", f)
        self.assertTrue(any("after access_date" in e for e in self.errs()))

    def test_bad_grade_fails(self):
        def f(rows): rows[0]["grade"] = "D"
        edit_csv(self.tmp / "data" / "supply_share.csv", f)
        self.assertTrue(any("grade must be" in e for e in self.errs()))

    def test_non_numeric_value_fails(self):
        def f(rows): rows[0]["value"] = "n/a"
        edit_csv(self.tmp / "data" / "company_results.csv", f)
        self.assertTrue(any("value is not a number" in e for e in self.errs()))

    def test_chart_value_not_matching_csv_fails(self):
        p = self.tmp / "docs" / "data" / "chart_manifest.json"
        m = json.loads(p.read_text(encoding="utf-8"))
        first = next(iter(m["charts"].values()))["points"][0]
        first["value"] += 5
        p.write_text(json.dumps(m), encoding="utf-8")
        self.assertTrue(any("shown value" in e for e in self.errs()))

    def test_chart_point_without_source_row_fails(self):
        p = self.tmp / "docs" / "data" / "chart_manifest.json"
        m = json.loads(p.read_text(encoding="utf-8"))
        next(iter(m["charts"].values()))["points"][0]["rows"] = []
        p.write_text(json.dumps(m), encoding="utf-8")
        self.assertTrue(any("no source row" in e for e in self.errs()))

    def test_chart_point_citing_unknown_row_fails(self):
        p = self.tmp / "docs" / "data" / "chart_manifest.json"
        m = json.loads(p.read_text(encoding="utf-8"))
        next(iter(m["charts"].values()))["points"][0]["rows"] = ["ZZ99"]
        p.write_text(json.dumps(m), encoding="utf-8")
        self.assertTrue(any("unknown rows" in e for e in self.errs()))

    def test_figure_link_mismatch_fails(self):
        pg = self.tmp / "docs" / "en.html"
        t = pg.read_text(encoding="utf-8")
        i = t.index('<a class="src')
        j = t.index('href="', i) + 6
        k = t.index('"', j)
        pg.write_text(t[:j] + "https://example.com/wrong" + t[k:], encoding="utf-8")
        self.assertTrue(any("link differs" in e for e in self.errs()))

    def test_figure_without_link_fails(self):
        pg = self.tmp / "docs" / "en.html"
        t = pg.read_text(encoding="utf-8")
        i = t.index('<span class="fig"')
        a = t.index("<a class=\"src", i)
        b = t.index("</a>", a) + 4
        pg.write_text(t[:a] + t[b:], encoding="utf-8")
        self.assertTrue(any("no source link" in e for e in self.errs()))

    def test_bad_prediction_fails(self):
        def f(rows): rows[0]["probability"] = "1.5"
        edit_csv(self.tmp / "data" / "predictions.csv", f)
        self.assertTrue(any("probability" in e for e in self.errs()))

    def test_prediction_due_before_made_fails(self):
        def f(rows): rows[1]["due"] = "2026-01-01"
        edit_csv(self.tmp / "data" / "predictions.csv", f)
        self.assertTrue(any("due is not after" in e for e in self.errs()))


if __name__ == "__main__":
    unittest.main()
