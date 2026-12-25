#!/usr/bin/env python3
"""Build the static site in docs/ from data/*.csv and content/*.html.

Standard library only.  Usage:  python build.py

* Every number shown in prose is written as a token [[ROW_ID]] and is rendered from the CSV row,
  with a superscript link to the source page.  Derived numbers use {{calc:name}} and are re-computed by validate.py.
* Charts are generated as inline SVG from the same rows; docs/data/chart_manifest.json lists which rows feed each mark.
"""
import csv, html, json, re, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA, DOCS, CONTENT = ROOT / "data", ROOT / "docs", ROOT / "content"
LANGS = ("ko", "en", "zh")
VALUE_FILES = ["prices_contract", "prices_spot", "supply_share", "company_results", "china", "demand"]
GREY = "#9aa0a6"
C_DRAM, C_NAND, C_V3 = "#2f3e55", "#8d97a8", "#6f86a8"   # products and vintages (not companies)
SAM, SKH, MIC, CXM, BIW = "#257de0", "#f47230", "#00b894", "#6a4ce2", "#ee7fac"   # one colour per company
INK, MUTED, GRID = "#1b1f23", "#5d6068", "#e4e0d6"


def read(name):
    with open(DATA / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


ROWS, EVENTS = {}, {}
for n in VALUE_FILES:
    for r in read(n + ".csv"):
        ROWS[r["id"]] = r
for r in read("events.csv"):
    EVENTS[r["id"]] = r
PREDS = read("predictions.csv")

# ------------------------------------------------------------------ formatting
QUAL = {
    "lower bound": {"ko": "{} 이상", "en": "at least {}", "zh": "至少{}"},
    "more than": {"ko": "{} 초과", "en": "more than {}", "zh": "超过{}"},
    "over": {"ko": "{} 초과", "en": "over {}", "zh": "超过{}"},
    "approx.": {"ko": "약 {}", "en": "about {}", "zh": "约{}"},
    "or lower": {"ko": "{} 이하", "en": "{} or lower", "zh": "{}或更低"},
}
UNIT_RE = re.compile(r"^(.*?)(?: \((lower bound|more than|over|approx\.|or lower)\))?$")


def g(x):
    s = f"{x:.4f}".rstrip("0").rstrip(".")
    return s.replace("-", "\u2212") if s.startswith("-") else s


def sg(x):
    return ("+" if x > 0 else "") + g(x)


ROUND_UNITS = ("USD bn", "CNY bn", "KRW tn")


def nf(v, exact, rounding=False):
    """Number formatting. Prose rounds money volumes sensibly; tooltips and tables keep the exact value."""
    from decimal import Decimal, ROUND_HALF_UP
    if exact or not rounding:
        s = f"{v:,.4f}".rstrip("0").rstrip(".")
    else:
        a = abs(v)
        q = Decimal("1") if a >= 500 else Decimal("0.1") if a >= 10 else Decimal("0.01")
        d = Decimal(repr(round(v, 6))).quantize(q, rounding=ROUND_HALF_UP)
        s = f"{d:,}"
        if "." in s:
            s = s.rstrip("0").rstrip(".")
    return s.replace("-", "\u2212")


# per-language unit patterns: (multiplier applied to the raw value, pattern)
LOC = {
    "ko": {"KRW tn": (1, "{}조 원"), "CNY bn": (10, "{}억 위안"), "USD bn": (10, "{}억 달러"), "USD": (1, "{}달러"), "USD/GB": (1, "GB당 {}달러"),
           "%": (1, "{}%"), "GB": (1, "{} GB"), "TB/s": (1, "{} TB/s"), "x": (1, "{}배"), "to 1": (1, "{}:1"), "k wafers/month": (0.1, "월 {}만 장")},
    "zh": {"KRW tn": (1, "{}万亿韩元"), "CNY bn": (10, "{}亿元"), "USD bn": (10, "{}亿美元"), "USD": (1, "{}美元"), "USD/GB": (1, "{}美元/GB"),
           "%": (1, "{}%"), "GB": (1, "{} GB"), "TB/s": (1, "{} TB/s"), "x": (1, "{}倍"), "to 1": (1, "{}:1"), "k wafers/month": (0.1, "月产{}万片")},
    "en": {"KRW tn": (1, "KRW {}tn"), "CNY bn": (1, "CNY {}bn"), "USD bn": (1, "${}bn"), "USD": (1, "${}"), "USD/GB": (1, "${}/GB"),
           "%": (1, "{}%"), "GB": (1, "{} GB"), "TB/s": (1, "{} TB/s"), "x": (1, "{}\u00d7"), "to 1": (1, "{}:1"), "k wafers/month": (1, "{}k wafers/mo")},
}
PCT = {"% QoQ": {"ko": "전 분기 대비 {}", "zh": "环比{}", "en": "{} QoQ"}, "% YoY": {"ko": "전년 대비 {}", "zh": "同比{}", "en": "{} YoY"}}
SEP = {"ko": "~", "zh": "\u2013", "en": "\u2013"}


def fmt_num(base, v, lang="en", exact=True, bare=False):
    if base in PCT:
        sgn = ("+" if v > 0 else "") + nf(v, True)
        return sgn + "%" if bare else PCT[base][lang].format(sgn + "%")
    if base.startswith("price as listed"):
        return nf(v, True)
    mul, pat = LOC[lang].get(base, (1, "{} " + base))
    x = v * mul
    txt = nf(round(x, 6), exact, base in ROUND_UNITS)
    return txt if bare else pat.format(txt)


def display(r, lang="en", exact=False):
    m = UNIT_RE.match(r["unit"])
    base, q = m.group(1), m.group(2)
    v = float(r["value"])
    lo, hi = r.get("value_low"), r.get("value_high")
    if lo != "" and hi != "" and float(lo) != float(hi):
        lo, hi = float(lo), float(hi)
        if base in PCT:
            a = ("+" if lo > 0 else "") + nf(lo, True)
            b = ("+" if hi > 0 and lo > 0 else "") + nf(hi, True)
            s = PCT[base][lang].format(f"{a}{SEP[lang]}{b}%")
        elif base in ("USD bn", "CNY bn", "KRW tn"):
            s = f"{fmt_num(base, v, lang, exact)} ({fmt_num(base, lo, lang, True, True)}{SEP[lang]}{fmt_num(base, hi, lang, True, True)})"
        else:
            s = f"{fmt_num(base, lo, lang, True)}{SEP[lang]}{fmt_num(base, hi, lang, True)}"
    else:
        s = fmt_num(base, v, lang, exact)
    if q:
        s = QUAL[q][lang].format(s)
    return s


# ------------------------------------------------------------------ registry for manifest
MAN = {"report_date": "2026-12-25", "charts": {}, "calcs": []}


def derive(formula, vals):
    if formula == "cumprod_mid":
        o = 1.0
        for v in vals:
            o *= 1 + v / 100
        return o
    return {"100_minus_sum": lambda: 100 - sum(vals), "margin_from_cost": lambda: (vals[0] - vals[1]) / vals[0] * 100,
            "ratio_pct": lambda: vals[0] / vals[1] * 100, "ratio": lambda: vals[0] / vals[1],
            "over_pct": lambda: (vals[0] / vals[1] - 1) * 100, "diff": lambda: vals[0] - vals[1]}[formula]()


def refval(ref):
    rid, _, part = ref.partition(":")
    return float(ROWS[rid][{"": "value", "hi": "value_high", "lo": "value_low"}[part]])


CALCS = {}


def calc(name, formula, refs, fmtfn):
    val = derive(formula, [refval(x) for x in refs])
    CALCS[name] = (val, fmtfn(val), refs, formula)
    MAN["calcs"].append({"name": name, "rows": refs, "formula": formula, "value": val})
    return val


def find(metric, entity, period):
    for r in ROWS.values():
        if r["metric"] == metric and r["entity"] == entity and r["period"] == period:
            return r["id"]
    raise KeyError((metric, entity, period))


calc("compound", "cumprod_mid", ["PC01", "PC05", "PC06", "PC07", "PC08"], lambda v: f"{v:.1f}")
calc("cx_gm", "margin_from_cost", ["CN01", "CN04"], lambda v: f"{v:.1f}")
calc("cx_lp", "ratio_pct", ["CN06", "CN01"], lambda v: f"{v:.0f}")
calc("cx_rev_top", "over_pct", ["CN01", "CN13:hi"], lambda v: f"{v:.0f}")
calc("cx_np_top", "over_pct", ["CN02", "CN14:hi"], lambda v: f"{v:.0f}")
calc("sec_ds", "ratio_pct", ["CO17", "CO16"], lambda v: f"{v:.1f}")
calc("dram_growth", "ratio", [find("DRAM industry revenue", "DRAM industry", "3Q26"), "SH01"], lambda v: f"{v:.1f}")
calc("spot_ddr4", "over_pct", ["PS04", "PS01"], lambda v: f"{v:.1f}".replace("-", "\u2212"))
calc("mu_guide", "over_pct", ["CO07", "CO01"], lambda v: f"{v:.1f}")
calc("ls_q", "over_pct", ["CN23", "CN24"], lambda v: f"{v:.1f}".replace("-", "\u2212"))
calc("sk_hbm", "diff", ["SH30", "SH33"], lambda v: f"{abs(v):.0f}")
calc("sam_hbm", "diff", ["SH31", "SH34"], lambda v: f"{abs(v):.0f}")
calc("idc_phone", "diff", ["DM01", "DM11"], lambda v: f"{abs(v):.1f}")
calc("idc_pc", "diff", ["DM03", "DM12"], lambda v: f"{abs(v):.1f}")
calc("others_3q26", "100_minus_sum", [find("DRAM revenue share", e, "3Q26") for e in ("Samsung", "SK hynix", "Micron")],
     lambda v: f"{v:.1f}")

# ------------------------------------------------------------------ UI text
UI = {
    "ko": dict(lang="ko", title="AI 메모리 수급 노트", sub="AI 수요가 HBM·DRAM·NAND 가격과 공급을 어떻게 바꾸는가, 심천·중국 공급 시각에서 본 분석",
               byline="2026-12-25 기준 · 투자 권유가 아님", srcsum="출처 전체 표 열기 (인쇄하면 자동으로 펼쳐짐)",
               nav=[("index.html", "한국어"), ("en.html", "English"), ("zh.html", "中文 1쪽"), ("field-check.html", "현장 점검표"), ("data/", "CSV")],
               table="표로 보기", kind=dict(fact="사실", estimate="추정", forecast="전망", **{"actual-reported": "보도된 결과"}, derived="내 계산"),
               src="출처", row="행", item="항목", value="값", grade="등급", legend_fact="사실(출처에 있는 것)", legend_est="추정(기관 추산)", legend_inf="내 판단",
               footer="작성자 DWLDW · 이 프로젝트는 AI 코딩 에이전트에게 지시해 만들었다.",
               appendix="부록: 자료표", print="인쇄하면 PDF로 깔끔하게 출력됩니다."),
    "en": dict(lang="en", title="AI Memory Watch", sub="How AI demand is reshaping HBM, DRAM and NAND pricing and supply, seen from Shenzhen and China",
               byline="As of 2026-12-25 · Not investment advice", srcsum="Show the full source table (opens automatically when printed)",
               nav=[("index.html", "한국어"), ("en.html", "English"), ("zh.html", "中文 1 page"), ("field-check.html", "Field-check form"), ("data/", "CSV")],
               table="View as table", kind=dict(fact="fact", estimate="estimate", forecast="forecast", **{"actual-reported": "reported outcome"}, derived="my calculation"),
               src="source", row="row", item="Item", value="Value", grade="Grade", legend_fact="Fact (stated by the source)", legend_est="Estimate (a firm's estimate)", legend_inf="My inference",
               footer="By DWLDW. Built by directing AI coding agents.",
               appendix="Appendix: data table", print="Print for a clean PDF."),
    "zh": dict(lang="zh", title="AI 存储观察", sub="AI 需求如何改变 HBM、DRAM 与 NAND 的价格和供给：深圳与中国视角",
               byline="截至 2026-12-25 · 非投资建议", srcsum="展开完整来源表（打印时自动展开）",
               nav=[("index.html", "한국어"), ("en.html", "English"), ("zh.html", "中文 1页"), ("field-check.html", "现场核查表"), ("data/", "CSV")],
               table="查看表格", kind=dict(fact="事实", estimate="估计", forecast="预测", **{"actual-reported": "已报告结果"}, derived="自行计算"),
               src="来源", row="行", item="项目", value="数值", grade="等级", legend_fact="事实（来源所述）", legend_est="估计（机构估算）", legend_inf="个人判断",
               footer="作者 DWLDW · 本项目由指挥 AI 编程代理完成。",
               appendix="附录：数据表", print="可直接打印为 PDF。"),
}

GRADE_TXT = {"A": "company filing / official", "B": "named research firm or major press", "C": "other (aggregator, portal)"}


def src_link(r, text=None):
    tip = f"{r['source_name']} | {r['pub_date']} | grade {r['grade']}"
    return (f'<a class="src g{r["grade"]}" href="{html.escape(r["source_url"])}" target="_blank" rel="noopener" '
            f'title="{html.escape(tip)}">{r["id"]}\u00b7{r["grade"]}</a>')


def fig(rid, lang, text=None):
    r = ROWS.get(rid) or EVENTS.get(rid)
    if r is None:
        raise KeyError(f"unknown row {rid}")
    if text is None:
        if rid in EVENTS:
            raise ValueError(f"event {rid} needs |text")
        text = display(r, lang)
        exact = display(r, lang, True)
        title = f' title="{html.escape(exact)}"' if exact != text else ""
    else:
        title = ""
    return f'<span class="fig" data-row="{rid}"{title}>{html.escape(text)}{src_link(r)}</span>'


# ------------------------------------------------------------------ chart machinery
W = 480
CHARTS = {}  # cid -> dict(points=[...])


class Chart:
    def __init__(self, cid, lang, title, note, h):
        self.cid, self.lang, self.title, self.note, self.h = cid, lang, title, note, h
        self.parts, self.points, self.defs, self.legend = [], [], [], []
        self.texture_ids = {}

    def hatch(self, color):
        key = color
        if key not in self.texture_ids:
            pid = f"h{self.cid}{len(self.texture_ids)}"
            self.texture_ids[key] = pid
            self.defs.append(f'<pattern id="{pid}" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
                             f'<rect width="6" height="6" fill="#fff"/><rect width="2.6" height="6" fill="{color}"/></pattern>')
        return f"url(#{self.texture_ids[key]})"

    def add(self, s):
        self.parts.append(s)

    def text(self, x, y, s, cls="t", anchor="middle", extra=""):
        self.add(f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" text-anchor="{anchor}" {extra}>{html.escape(s)}</text>')

    def point(self, label, rows, value, shown, kind, formula=None):
        pt = {"label": label, "rows": rows, "value": value, "shown": shown, "kind": kind}
        if formula:
            pt["formula"] = formula
        self.points.append(pt)
        return pt

    def mark(self, tag, attrs, label, rows, value, shown, kind, formula=None):
        self.point(label, rows, value, shown, kind, formula)
        tip = f"{label}: {shown} | {UI[self.lang]['kind'].get(kind, kind)} | {';'.join(rows)}"
        a = " ".join(f'{k}="{v}"' for k, v in attrs.items())
        self.add(f'<{tag} class="mark" tabindex="0" {a} data-rows="{";".join(rows)}" data-tip="{html.escape(tip)}"/>')

    def html(self):
        u = UI[self.lang]
        CHARTS[self.cid + "_" + self.lang] = {"points": [{k: v for k, v in p.items() if k != "shown"} for p in self.points]}
        leg = "".join(f'<span class="lg"><i style="background:{c}"></i>{html.escape(t)}</span>' if c else
                      f'<span class="lg"><i class="hatchsw"></i>{html.escape(t)}</span>' for c, t in self.legend)
        svg = (f'<svg viewBox="0 0 {W} {self.h}" role="img" aria-label="{html.escape(self.title)}"><defs>{"".join(self.defs)}</defs>'
               + "".join(self.parts) + "</svg>")
        trs = []
        for p in self.points:
            links = " ".join(src_link(ROWS[i.partition(":")[0]]) for i in p["rows"][:1])
            more = f' <span class="more">+{len(p["rows"]) - 1}</span>' if len(p["rows"]) > 1 else ""
            trs.append(f'<tr><td>{html.escape(p["label"])}</td><td class="n">{html.escape(p["shown"])}</td>'
                       f'<td>{html.escape(u["kind"].get(p["kind"], p["kind"]))}</td><td>{links}{more}</td></tr>')
        tbl = (f'<details><summary>{u["table"]}</summary><table><thead><tr><th>{u["item"]}</th><th>{u["value"]}</th><th></th>'
               f'<th>{u["src"]}</th></tr></thead><tbody>{"".join(trs)}</tbody></table></details>')
        return (f'<figure class="chart" id="fig-{self.cid}"><figcaption><b>{html.escape(self.title)}</b>'
                f'<span>{html.escape(self.note)}</span></figcaption><div class="legend">{leg}</div>{svg}{tbl}</figure>')


def scale(d0, d1, r0, r1):
    return lambda v: r0 + (v - d0) / (d1 - d0) * (r1 - r0)


def axis_y(c, ys, ticks, x0, x1, fmt=lambda v: g(v)):
    for t in ticks:
        y = ys(t)
        c.add(f'<line x1="{x0}" x2="{x1}" y1="{y:.1f}" y2="{y:.1f}" stroke="{INK if t == 0 else GRID}" stroke-width="{1 if t == 0 else 0.8}"/>')
        c.text(x0 - 5, y + 4, fmt(t), "ax", "end")


# ---- labels per language
L = {
    "ko": dict(q="분기", dram="범용 DRAM", nand="NAND", fc="전망(빗금)", act="보도된 결과(꽉 찬 색)", mid="중앙값",
               c_contract=("계약 가격의 분기별 변동: 범용 DRAM과 NAND", "막대는 보도된 범위(전 분기 대비 %). 빗금은 전망. 2026년 2분기 이후의 확정 결과는 확인하지 못했다."),
               c_rev=("전망은 얼마나 틀렸나: 수정 경로", "각 점은 그 시점에 발표된 범위의 중앙값이다. 빈 원은 전망, 채운 원은 보도된 결과."),
               c_comp=("내 계산: 계약가를 복리로 이어 붙이면", "2025년 3분기 = 1.0. 분기별 범위의 중앙값을 차례로 곱했다. 전망치가 섞여 있어 공식 지수는 아니다."),
               c_spot=("현물 가격: 12월 약세", "단위가 달라 두 패널로 나눠 그렸다. 점은 TrendForce가 보도한 평균가."),
               c_share=("DRAM 매출 점유율: 삼성·SK하이닉스·마이크론", "TrendForce 집계. 기타는 100에서 세 회사 합계를 뺀 값이며(내 계산) CXMT 등이 들어간다."),
               c_hbm=("HBM 매출 점유율(Counterpoint)", "2025년 3분기와 2026년 3분기 비교. 마이크론의 전년 수치는 기사에 없다."),
               c_margin=("누가 이익을 가져가나: 이익률 비교", "영업이익률(꽉 찬 색)과 매출총이익률(빗금)은 서로 다른 지표라 같은 기준의 비교가 아니다."),
               c_idc=("수요 쪽 충격: IDC의 출하량 전망 수정", "2월 전망보다 12월 전망이 더 나쁘다. 전년 대비 %."),
               c_cxmt=("CXMT 2026년 상반기: 사전 범위와 실제", "단위 10억 위안. 빗금은 IPO 심사 단계에서 보도된 범위, 꽉 찬 막대는 반기보고서의 실제 값."),
               rev_dram="26년 1분기 DRAM", rev_nand="26년 1분기 NAND", rev_nand4="26년 4분기 NAND",
               s_jan="1월 5일 전망", s_feb="2월 2일 상향", s_act="6월 1일 결과", s_sep="9월 30일 전망", s_nov="11월 19일 하향",
               ddr4="DDR4 1Gx8 3200 평균가(USD)", nandw="NAND 512Gb TLC 웨이퍼(USD)", others="기타(내 계산)",
               samsung="삼성", sk="SK하이닉스", micron="마이크론", y25="2025 3Q", y26="2026 3Q",
               feb="2026년(2월 전망)", dec="2026년(12월 전망)", dec27="2027년(12월 전망)", phone="스마트폰", pc="PC",
               guided="사전 범위", actual="실제", rev="매출", np="순이익(지배주주)",
               m_sk="SK하이닉스 영업이익률", m_mu="마이크론 매출총이익률", m_sam="삼성 DS 영업이익률(계산)", m_cx="CXMT 매출총이익률(계산)", m_bw="BIWIN 매출총이익률"),
    "en": dict(q="Quarter", dram="Conventional DRAM", nand="NAND", fc="Forecast (hatched)", act="Reported outcome (solid)", mid="midpoint",
               c_contract=("Contract price change by quarter: conventional DRAM and NAND", "Bars show the published range (% QoQ). Hatched = forecast. No confirmed outcome after 1Q26 was opened."),
               c_rev=("How wrong were the forecasts: revision paths", "Each dot is the midpoint of a published range. Open dot = forecast, filled dot = reported outcome."),
               c_comp=("My calculation: compounding the contract-price path", "3Q25 = 1.0. Multiplies each quarter's range midpoint. Mixes forecasts with outcomes; not an official index."),
               c_spot=("Spot prices: December weakness", "Two measures drawn separately (small multiples). Dots are averages quoted by TrendForce."),
               c_share=("DRAM revenue share: Samsung, SK hynix, Micron", "TrendForce tallies. Others = 100 minus the three (my calculation; includes CXMT)."),
               c_hbm=("HBM revenue share (Counterpoint)", "3Q25 versus 3Q26. Micron's year-earlier figure is not in the article."),
               c_margin=("Who captures the rent: margin comparison", "Operating margin (solid) and gross margin (hatched) are different measures; not like for like."),
               c_idc=("Demand-side shock: IDC's 2026 and 2027 shipment forecasts, revised", "December forecast is worse than February's. % YoY."),
               c_cxmt=("CXMT first half 2026: range pre-announced versus actual", "CNY bn. The hatched range was reported at the IPO review stage; the solid bar is the half-year report."),
               rev_dram="1Q26 DRAM", rev_nand="1Q26 NAND", rev_nand4="4Q26 NAND",
               s_jan="5 Jan forecast", s_feb="2 Feb revision", s_act="1 Jun outcome", s_sep="30 Sep forecast", s_nov="19 Nov revision",
               ddr4="DDR4 1Gx8 3200 average (USD)", nandw="NAND 512Gb TLC wafer (USD)", others="Others (my calc.)",
               samsung="Samsung", sk="SK hynix", micron="Micron", y25="3Q25", y26="3Q26",
               feb="2026 (Feb forecast)", dec="2026 (Dec forecast)", dec27="2027 (Dec forecast)", phone="Smartphones", pc="PCs",
               guided="Pre-announced range", actual="Actual", rev="Revenue", np="Net profit (attributable)",
               m_sk="SK hynix operating margin", m_mu="Micron gross margin", m_sam="Samsung DS operating margin (calc.)", m_cx="CXMT gross margin (calc.)", m_bw="BIWIN gross margin"),
    "zh": dict(q="季度", dram="常规 DRAM", nand="NAND", fc="预测（斜纹）", act="已报告结果（实心）", mid="中值",
               c_contract=("合约价按季度变化：常规 DRAM 与 NAND", "柱为公布区间（环比 %）。斜纹为预测。1Q26 之后未能查到确认结果。"),
               c_rev=("预测被修正了多少", "每个点为区间中值。空心为预测，实心为已报告结果。"),
               c_comp=("自行计算：合约价路径复合", "3Q25 = 1.0。各季区间中值连乘。含预测，非官方指数。"),
               c_spot=("现货价：12 月走弱", "两个指标分图绘制。点为 TrendForce 报告的均价。"),
               c_share=("DRAM 营收份额：三星、SK 海力士、美光", "TrendForce 统计。其他 = 100 减三家（自行计算，含 CXMT）。"),
               c_hbm=("HBM 营收份额（Counterpoint）", "2025 年 3 季度对 2026 年 3 季度。美光上年数据文中未给出。"),
               c_margin=("谁拿走了利润：利润率比较", "营业利润率（实心）与毛利率（斜纹）口径不同，不能直接比较。"),
               c_idc=("需求端冲击：IDC 对 2026、2027 出货量预测的修正", "12 月预测比 2 月更差。同比 %。"),
               c_cxmt=("CXMT 2026 上半年：事前区间与实际", "十亿元人民币。区间（斜纹）为 IPO 审核阶段报道，实际（实心）为半年报。"),
               rev_dram="1Q26 DRAM", rev_nand="1Q26 NAND", rev_nand4="4Q26 NAND",
               s_jan="1月5日预测", s_feb="2月2日上调", s_act="6月1日结果", s_sep="9月30日预测", s_nov="11月19日下调",
               ddr4="DDR4 1Gx8 3200 均价（美元）", nandw="NAND 512Gb TLC 晶圆（美元）", others="其他（自行计算）",
               samsung="三星", sk="SK 海力士", micron="美光", y25="2025 3Q", y26="2026 3Q",
               feb="2026（2月预测）", dec="2026（12月预测）", dec27="2027（12月预测）", phone="手机", pc="PC",
               guided="事前区间", actual="实际", rev="营收", np="归母净利润",
               m_sk="SK 海力士 营业利润率", m_mu="美光 毛利率", m_sam="三星 DS 营业利润率（计算）", m_cx="CXMT 毛利率（计算）", m_bw="佰维 毛利率"),
}


def rng_txt(r):
    lo, hi = float(r["value_low"]), float(r["value_high"])
    return f"{g(lo)}\u2013{g(hi)}"


def chart_contract(lang):
    t, l = L[lang], L[lang]
    c = Chart("contract", lang, *t["c_contract"], 300)
    qs = ["4Q25", "1Q26", "2Q26", "3Q26", "4Q26", "1Q27"]
    dram = {"4Q25": "PC01", "1Q26": "PC05", "2Q26": "PC06", "3Q26": "PC07", "4Q26": "PC08"}
    nand = {"1Q26": "PC11", "2Q26": "PC12", "3Q26": "PC13", "4Q26": "PC15", "1Q27": "PC16"}
    x0, x1, y0, y1 = 40, W - 8, 24, 250
    ys = scale(-10, 100, y1, y0)
    axis_y(c, ys, [0, 25, 50, 75, 100], x0, x1)
    gw = (x1 - x0) / len(qs)
    bw = 24
    c.legend = [(C_DRAM, l["dram"]), (C_NAND, l["nand"]), (None, l["fc"])]
    for i, q in enumerate(qs):
        cx = x0 + gw * (i + .5)
        c.text(cx, y1 + 18, q, "ax")
        for rid_map, col, dx in ((dram, C_DRAM, -bw / 2 - 1), (nand, C_NAND, bw / 2 + 1)):
            rid = rid_map.get(q)
            if not rid:
                continue
            r = ROWS[rid]
            lo, hi = float(r["value_low"]), float(r["value_high"])
            top, bot = ys(hi), ys(lo)
            hgt = max(bot - top, 3)
            fill = col if r["kind"] == "actual-reported" else c.hatch(col)
            c.mark("rect", dict(x=f"{cx + dx - bw / 2:.1f}", y=f"{top:.1f}", width=bw, height=f"{hgt:.1f}", fill=fill, stroke=col, **{"stroke-width": 1.4}),
                   f"{q} {l['dram'] if col == C_DRAM else l['nand']}", [rid], float(r["value"]), display(r, lang, True), r["kind"])
            if col == C_DRAM:
                c.text(cx + dx + 12, top - 4, rng_txt(r), "vl", "end")
            else:
                c.text(cx + dx - 12, top - 4, rng_txt(r), "vl", "start")
    return c


def chart_revisions(lang):
    l = L[lang]
    c = Chart("revisions", lang, *l["c_rev"], 190)
    items = [(l["rev_dram"], [("PC03", l["s_jan"]), ("PC04", l["s_feb"]), ("PC05", l["s_act"])], C_DRAM),
             (l["rev_nand"], [("PC10", l["s_jan"]), ("PC11", l["s_feb"])], C_NAND),
             (l["rev_nand4"], [("PC14", l["s_sep"]), ("PC15", l["s_nov"])], C_NAND)]
    x0, x1 = 100, W - 22
    xs = scale(0, 100, x0, x1)
    for t in (0, 25, 50, 75, 100):
        c.add(f'<line x1="{xs(t):.1f}" x2="{xs(t):.1f}" y1="14" y2="156" stroke="{GRID}"/>')
        c.text(xs(t), 174, f"{t}%", "ax")
    for i, (name, steps, col) in enumerate(items):
        y = 44 + i * 46
        c.text(x0 - 10, y + 4, name, "ax", "end")
        mids = [float(ROWS[rid]["value"]) for rid, _ in steps]
        c.add(f'<line x1="{xs(min(mids)):.1f}" x2="{xs(max(mids)):.1f}" y1="{y}" y2="{y}" stroke="{col}" stroke-width="2"/>')
        for j, (rid, lab) in enumerate(steps):
            r = ROWS[rid]
            filled = r["kind"] == "actual-reported"
            c.mark("circle", dict(cx=f"{xs(float(r['value'])):.1f}", cy=y, r=6.5, fill=col if filled else "#fff", stroke=col, **{"stroke-width": 2}),
                   f"{name} {lab}", [rid], float(r["value"]), display(r, lang, True), r["kind"])
            dy = -11 if j % 2 == 0 else 20
            c.text(xs(float(r["value"])), y + dy, f"{rng_txt(r)}", "vl")
    return c


def chart_compound(lang):
    l = L[lang]
    c = Chart("compound", lang, *l["c_comp"], 230)
    steps = [("4Q25", ["PC01"]), ("1Q26", ["PC01", "PC05"]), ("2Q26", ["PC01", "PC05", "PC06"]),
             ("3Q26", ["PC01", "PC05", "PC06", "PC07"]), ("4Q26", ["PC01", "PC05", "PC06", "PC07", "PC08"])]
    x0, x1, y0, y1 = 36, W - 10, 20, 190
    ys = scale(0, 7, y1, y0)
    axis_y(c, ys, [0, 2, 4, 6], x0, x1, lambda v: f"{v}\u00d7")
    gw = (x1 - x0) / len(steps)
    c.add(f'<text x="{x0 + 2}" y="{ys(1) - 4}" class="ax">1.0 = 3Q25</text><line x1="{x0}" x2="{x1}" y1="{ys(1):.1f}" y2="{ys(1):.1f}" stroke="{INK}" stroke-dasharray="3 3" stroke-width=".8"/>')
    for i, (q, ids) in enumerate(steps):
        val = derive("cumprod_mid", [float(ROWS[x]["value"]) for x in ids])
        cx = x0 + gw * (i + .5)
        fcast = any(ROWS[x]["kind"] == "forecast" for x in ids)
        top = ys(val)
        c.mark("rect", dict(x=f"{cx - 22:.1f}", y=f"{top:.1f}", width=44, height=f"{y1 - top:.1f}", fill=c.hatch(C_DRAM) if fcast else C_DRAM, stroke=C_DRAM, **{"stroke-width": 1.4}),
               q, ids, val, f"{val:.2f}\u00d7", "derived", "cumprod_mid")
        c.text(cx, top - 5, f"{val:.1f}\u00d7", "vl")
        c.text(cx, y1 + 17, q, "ax")
    c.legend = [(C_DRAM, l["act"]), (None, l["fc"])]
    return c


def chart_spot(lang):
    l = L[lang]
    c = Chart("spot", lang, *l["c_spot"], 235)

    def panel(x0, x1, title, pts, ymin, ymax, ticks, col, fmt):
        ys = scale(ymin, ymax, 180, 48)
        xs = scale(0, len(pts) - 1, x0 + 26, x1 - 26)
        c.text(x0, 24, title, "pt", "start")
        for t in ticks:
            c.add(f'<line x1="{x0}" x2="{x1}" y1="{ys(t):.1f}" y2="{ys(t):.1f}" stroke="{GRID}"/>')
            c.text(x0 - 4, ys(t) + 4, fmt(t), "ax", "end")
        coords = [(xs(k), ys(float(ROWS[rid]["value"]))) for k, rid in enumerate(pts)]
        c.add('<polyline fill="none" stroke="%s" stroke-width="2" points="%s"/>' % (col, " ".join(f"{a:.1f},{b:.1f}" for a, b in coords)))
        for k, (rid, (a, b)) in enumerate(zip(pts, coords)):
            r = ROWS[rid]
            c.mark("circle", dict(cx=f"{a:.1f}", cy=f"{b:.1f}", r=5, fill=col, stroke="#fff", **{"stroke-width": 2}),
                   f"{title} {r['period']}", [rid], float(r["value"]), display(r, lang, True), r["kind"])
            # value label sits above the point, on a white halo so the line never runs through it
            c.add(f'<text x="{a:.1f}" y="{b - 11:.1f}" class="vl halo" text-anchor="middle">{fmt(float(r["value"]), True)}</text>')
            per = r["period"].replace("week ending ", "")
            c.text(a, 200, f"{int(per[-5:-3])}/{int(per[-2:])}", "ax")

    panel(44, 262, l["ddr4"], ["PS01", "PS02", "PS03", "PS04"], 37.5, 41.5, [38, 39, 40, 41], C_DRAM, lambda v, e=False: f"{v:.2f}" if e else f"{v:g}")
    panel(300, W - 6, l["nandw"], ["PS05", "PS06"], 9.0, 9.6, [9.0, 9.2, 9.4, 9.6], C_NAND, lambda v, e=False: f"{v:.3f}" if e else f"{v:.1f}")
    return c


def chart_share(lang):
    l = L[lang]
    c = Chart("share", lang, *l["c_share"], 300)
    pers = ["4Q25", "1Q26", "2Q26", "3Q26"]
    x0, x1, y0, y1 = 36, W - 8, 34, 255
    ys = scale(0, 100, y1, y0)
    axis_y(c, ys, [0, 25, 50, 75, 100], x0, x1, lambda v: f"{v:g}%")
    gw = (x1 - x0) / 4
    cols = [(l["samsung"], "Samsung", SAM), (l["sk"], "SK hynix", SKH), (l["micron"], "Micron", MIC)]
    c.legend = [(SAM, l["samsung"]), (SKH, l["sk"]), (MIC, l["micron"]), (GREY, l["others"])]
    for i, p in enumerate(pers):
        cx = x0 + gw * (i + .5)
        base = 0
        ids = []
        for nm, ent, col in cols:
            rid = find("DRAM revenue share", ent, p)
            ids.append(rid)
            v = float(ROWS[rid]["value"])
            top, bot = ys(base + v), ys(base)
            c.mark("rect", dict(x=f"{cx - 27:.1f}", y=f"{top + 1:.1f}", width=54, height=f"{max(bot - top - 2, 1):.1f}", fill=col),
                   f"{p} {nm}", [rid], v, f"{g(v)}%", "fact")
            c.text(cx, (top + bot) / 2 + 4, f"{v:.1f}", "vw")
            base += v
        oth = 100 - base
        top, bot = ys(100), ys(base)
        c.mark("rect", dict(x=f"{cx - 27:.1f}", y=f"{top + 1:.1f}", width=54, height=f"{bot - top - 2:.1f}", fill=GREY),
               f"{p} {l['others']}", ids, oth, f"{oth:.1f}%", "derived", "100_minus_sum")
        tot = ROWS[find("DRAM industry revenue", "DRAM industry", p)]
        c.text(cx, 18, f"${g(float(tot['value']))}bn", "vl")
        c.text(cx, y1 + 17, p, "ax")
        c.parts.append("")
        c.point(f"{p} total", [tot["id"]], float(tot["value"]), display(tot, lang, True), "fact")
    return c


def chart_hbm(lang):
    l = L[lang]
    c = Chart("hbm", lang, *l["c_hbm"], 200)
    x0, x1 = 90, W - 40
    xs = scale(0, 70, x0, x1)
    for t in (0, 20, 40, 60):
        c.add(f'<line x1="{xs(t):.1f}" x2="{xs(t):.1f}" y1="12" y2="168" stroke="{GRID}"/>')
        c.text(xs(t), 186, f"{t}%", "ax")
    data = [(l["sk"], SKH, "SK hynix", "SH33", "SH30"), (l["samsung"], SAM, "Samsung", "SH34", "SH31"), (l["micron"], MIC, "Micron", None, "SH32")]
    c.legend = [(SAM, l["y26"] + " " + l["samsung"]), (None, l["y25"])]
    for i, (nm, col, ent, old, new) in enumerate(data):
        y = 20 + i * 52
        c.text(x0 - 8, y + 24, nm, "ax", "end")
        if old:
            r = ROWS[old]
            v = float(r["value"])
            c.mark("rect", dict(x=x0, y=y, width=f"{xs(v) - x0:.1f}", height=19, fill=c.hatch(col), stroke=col, **{"stroke-width": 1.2}),
                   f"{nm} {l['y25']}", [old], v, display(r, lang, True), r["kind"])
            c.text(xs(v) + 4, y + 14, f"{g(v)}", "vl", "start")
        r = ROWS[new]
        v = float(r["value"])
        c.mark("rect", dict(x=x0, y=y + 21, width=f"{xs(v) - x0:.1f}", height=19, fill=col),
               f"{nm} {l['y26']}", [new], v, display(r, lang, True), r["kind"])
        c.text(xs(v) + 4, y + 36, f"{g(v)}", "vl", "start")
    return c


def chart_margin(lang):
    l = L[lang]
    c = Chart("margin", lang, *l["c_margin"], 220)
    x0, x1 = 170, W - 36
    xs = scale(0, 100, x0, x1)
    for t in (0, 25, 50, 75, 100):
        c.add(f'<line x1="{xs(t):.1f}" x2="{xs(t):.1f}" y1="8" y2="190" stroke="{GRID}"/>')
        c.text(xs(t), 208, f"{t}%", "ax")
    items = [(l["m_mu"], ["CO04"], None, MIC, True), (l["m_cx"], ["CN01", "CN04"], "margin_from_cost", CXM, True),
             (l["m_sk"], ["CO12"], None, SKH, False), (l["m_sam"], ["CO17", "CO16"], "ratio_pct", SAM, False),
             (l["m_bw"], ["CN30"], None, BIW, True)]
    c.legend = [(None, "gross margin"), (C_DRAM, "operating margin")] if lang == "en" else [(None, "매출총이익률" if lang == "ko" else "毛利率"), (C_DRAM, "영업이익률" if lang == "ko" else "营业利润率")]
    for i, (nm, ids, formula, col, gross) in enumerate(items):
        y = 12 + i * 36
        vals = [float(ROWS[x]["value"]) for x in ids]
        v = derive(formula, vals) if formula else vals[0]
        c.text(x0 - 8, y + 17, nm, "ax", "end")
        c.mark("rect", dict(x=x0, y=y, width=f"{xs(v) - x0:.1f}", height=24, fill=c.hatch(col) if gross else col, stroke=col, **{"stroke-width": 1.2}),
               nm, ids, v, f"{v:.1f}%", "derived" if formula else ROWS[ids[0]]["kind"], formula)
        c.text(xs(v) + 4, y + 17, f"{v:.1f}", "vl", "start")
    return c


def chart_idc(lang):
    l = L[lang]
    c = Chart("idc", lang, *l["c_idc"], 270)
    x0, x1, y0, y1 = 40, W - 8, 20, 225
    ys = scale(-16, 0, y1, y0)
    axis_y(c, ys, [-15, -10, -5, 0], x0, x1, lambda v: f"{v:g}%".replace("-", "\u2212"))
    gw = (x1 - x0) / 2
    groups = [(l["phone"], [("DM11", l["feb"], C_NAND, True), ("DM01", l["dec"], C_DRAM, False), ("DM02", l["dec27"], C_V3, False)]),
              (l["pc"], [("DM12", l["feb"], C_NAND, True), ("DM03", l["dec"], C_DRAM, False), ("DM04", l["dec27"], C_V3, False)])]
    c.legend = [(None, l["feb"]), (C_DRAM, l["dec"]), (C_V3, l["dec27"])]
    for i, (gn, bars) in enumerate(groups):
        cx = x0 + gw * (i + .5)
        c.text(cx, 262, gn, "ax")
        for j, (rid, lab, col, hatched) in enumerate(bars):
            r = ROWS[rid]
            v = float(r["value"])
            bx = cx + (j - 1) * 52 - 22
            c.mark("rect", dict(x=f"{bx:.1f}", y=f"{ys(0):.1f}", width=44, height=f"{ys(v) - ys(0):.1f}", fill=c.hatch(col) if hatched else col, stroke=col, **{"stroke-width": 1.2}),
                   f"{gn} {lab}", [rid], v, display(r, lang, True), r["kind"])
            c.text(bx + 22, ys(v) + 15, f"{v:.1f}".replace("-", "\u2212"), "vl")
    return c


def chart_cxmt(lang):
    l = L[lang]
    c = Chart("cxmt", lang, *l["c_cxmt"], 250)
    x0, x1, y0, y1 = 40, W - 8, 24, 205
    ys = scale(0, 160, y1, y0)
    axis_y(c, ys, [0, 40, 80, 120, 160], x0, x1)
    gw = (x1 - x0) / 2
    c.legend = [(None, l["guided"]), (CXM, l["actual"])]
    for i, (nm, gid, aid) in enumerate([(l["rev"], "CN13", "CN01"), (l["np"], "CN14", "CN02")]):
        cx = x0 + gw * (i + .5)
        r = ROWS[gid]
        lo, hi = float(r["value_low"]), float(r["value_high"])
        c.mark("rect", dict(x=f"{cx - 56:.1f}", y=f"{ys(hi):.1f}", width=50, height=f"{ys(lo) - ys(hi):.1f}", fill=c.hatch(CXM), stroke=CXM, **{"stroke-width": 1.4}),
               f"{nm} {l['guided']}", [gid], float(r["value"]), display(r, lang, True), r["kind"])
        c.text(cx - 31, ys(hi) - 5, rng_txt(r), "vl")
        a = ROWS[aid]
        v = float(a["value"])
        c.mark("rect", dict(x=f"{cx + 6:.1f}", y=f"{ys(v):.1f}", width=50, height=f"{y1 - ys(v):.1f}", fill=CXM),
               f"{nm} {l['actual']}", [aid], v, display(a, lang, True), a["kind"])
        c.text(cx + 31, ys(v) - 5, g(v), "vl")
        c.text(cx, y1 + 18, nm, "ax")
    return c


CHART_FUNCS = {"contract": chart_contract, "revisions": chart_revisions, "compound": chart_compound, "spot": chart_spot,
               "share": chart_share, "hbm": chart_hbm, "margin": chart_margin, "idc": chart_idc, "cxmt": chart_cxmt}

# ------------------------------------------------------------------ tables
def table_predictions(lang):
    head = dict(ko=("번호", "예측", "확률", "기한", "확인 방법", "근거"), en=("ID", "Prediction", "Probability", "Due", "How it will be checked", "Basis"),
                zh=("编号", "预测", "概率", "到期", "核对方式", "依据"))[lang]
    stat = dict(ko="진행 중", en="open", zh="未到期")[lang]
    out = [f'<div class="tw"><table class="pred"><thead><tr>{"".join(f"<th>{h}</th>" for h in head)}</tr></thead><tbody>']
    for p in PREDS:
        basis = " ".join(src_link(ROWS[b] if b in ROWS else {**EVENTS[b], "id": b}) for b in p["basis_rows"].split(";") if b)
        out.append(f'<tr><td>{p["id"]}<br><small>{stat}</small></td><td>{html.escape(p["statement"])}</td><td class="n">{int(float(p["probability"]) * 100)}%</td>'
                   f'<td>{p["due"]}</td><td>{html.escape(p["resolution_rule"])}<br><small>{html.escape(p["resolution_source"])}</small></td><td>{basis}</td></tr>')
    out.append("</tbody></table></div>")
    return "".join(out)


def table_conflicts(lang):
    groups = {}
    for r in ROWS.values():
        if r["conflict_group"]:
            groups.setdefault(r["conflict_group"], []).append(r)
    hd = dict(ko=("항목", "자료 A", "자료 B"), en=("Item", "Source A", "Source B"), zh=("项目", "来源 A", "来源 B"))[lang]
    out = [f'<div class="tw"><table><thead><tr>{"".join(f"<th>{h}</th>" for h in hd)}</tr></thead><tbody>']
    for gname, rs in groups.items():
        out.append(f'<tr><td>{html.escape(gname)}</td>')
        for r in rs[:2]:
            out.append(f'<td>{html.escape(r["entity"] + " " + r["period"])}: {fig(r["id"], lang)}</td>')
        out.append("</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def table_grades(lang):
    cnt = {"A": 0, "B": 0, "C": 0}
    for r in list(ROWS.values()) + list(EVENTS.values()):
        cnt[r["grade"]] += 1
    key = dict(ko=("등급", "기준", "행 수"), en=("Grade", "Meaning", "Rows"), zh=("等级", "含义", "行数"))[lang]
    mean = {"ko": {"A": "회사 공시·공식 문서", "B": "이름 있는 리서치 회사·주요 언론", "C": "그 밖(포털·집계 사이트)"},
            "en": GRADE_TXT, "zh": {"A": "公司披露/官方文件", "B": "知名研究机构/主流媒体", "C": "其他（门户、聚合站）"}}[lang]
    out = [f'<div class="tw"><table class="small"><thead><tr>{"".join(f"<th>{h}</th>" for h in key)}</tr></thead><tbody>']
    for k in "ABC":
        out.append(f"<tr><td>{k}</td><td>{mean[k]}</td><td class='n'>{cnt[k]}</td></tr>")
    out.append(f"<tr><td></td><td>total</td><td class='n'>{sum(cnt.values())}</td></tr></tbody></table></div>")
    return "".join(out)


def table_all(lang):
    u = UI[lang]
    out = [f'<div class="tw"><table class="small all"><thead><tr><th>id</th><th>metric</th><th>entity</th><th>period</th><th>{u["value"]}</th><th>{u["grade"]}</th><th>{u["src"]}</th></tr></thead><tbody>']
    for r in ROWS.values():
        out.append(f'<tr id="r-{r["id"]}"><td>{r["id"]}</td><td>{html.escape(r["metric"])}</td><td>{html.escape(r["entity"])}</td><td>{html.escape(r["period"])}</td>'
                   f'<td class="n">{html.escape(display(r, lang, True))}</td><td>{r["grade"]}</td><td><a href="{html.escape(r["source_url"])}" target="_blank" rel="noopener">{html.escape(r["source_name"])}</a> ({r["pub_date"]})</td></tr>')
    for r in EVENTS.values():
        out.append(f'<tr id="r-{r["id"]}"><td>{r["id"]}</td><td colspan="4">{html.escape(r["date"] + " - " + r["claim"])}</td><td>{r["grade"]}</td>'
                   f'<td><a href="{html.escape(r["source_url"])}" target="_blank" rel="noopener">{html.escape(r["source_name"])}</a> ({r["pub_date"]})</td></tr>')
    out.append("</tbody></table></div>")
    return "".join(out)


TABLES = {"predictions": table_predictions, "conflicts": table_conflicts, "grades": table_grades, "all": table_all}

# ------------------------------------------------------------------ page assembly
TOK = re.compile(r"\[\[([A-Z]{2}\d+)(?:\|([^\]]*))?\]\]")
CTOK = re.compile(r"\{\{(chart|table|calc):([a-z0-9_]+)\}\}")


def render(fragment, lang):
    def t1(m):
        return fig(m.group(1), lang, m.group(2))

    def t2(m):
        kind, name = m.group(1), m.group(2)
        if kind == "chart":
            return CHART_FUNCS[name](lang).html()
        if kind == "table":
            if name == "all":
                return f'<details class="srcall"><summary>{UI[lang]["srcsum"]}</summary>{TABLES[name](lang)}</details>'
            return TABLES[name](lang)
        val, shown, refs, formula = CALCS[name]
        title = "calc: " + formula + " of " + ", ".join(refs)
        return f'<span class="calc" title="{html.escape(title)}">{shown}</span>'

    s = CTOK.sub(t2, fragment)
    return TOK.sub(t1, s)


CSS = """
:root{--ink:#161a22;--muted:#586070;--paper:#fcfcfd;--card:#fff;--rule:#dfe2e8;--link:#1b4fb3;--accent:#b42318;--tint:#fdf1ef}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
html[lang=ko] body{word-break:keep-all;overflow-wrap:break-word}
body{margin:0;background:var(--paper);color:var(--ink);font:17px/1.75 "Segoe UI","Malgun Gothic","Noto Sans KR","Microsoft YaHei","PingFang SC",system-ui,sans-serif;font-variant-numeric:lining-nums;font-feature-settings:"lnum" 1}
.wrap{max-width:820px;margin:0 auto;padding:0 20px 80px}
header.top{padding:22px 0 6px}
nav{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:14px;margin-bottom:22px;color:var(--muted)}
nav a{color:var(--muted);text-decoration:none;border-bottom:1px solid transparent}nav a:hover{color:var(--ink)}
nav a[aria-current]{color:var(--ink);font-weight:700;border-bottom-color:var(--ink)}
h1{font:800 32px/1.2 "Segoe UI","Malgun Gothic","Noto Sans KR","Microsoft YaHei",system-ui,sans-serif;margin:0 0 6px;letter-spacing:-.015em}
.sub{color:var(--muted);margin:0;font-size:15.5px;line-height:1.55}
.byline{font-size:13.5px;color:var(--muted);margin-top:8px;font-weight:600}
.lead{margin:22px 0 8px;padding-top:18px;border-top:3px solid var(--ink)}
.answer{font-size:26px;line-height:1.45;font-weight:800;letter-spacing:-.01em;margin:0 0 16px}
.answer em{font-style:normal;color:var(--accent)}
h2{font:700 23px/1.3 "Segoe UI","Malgun Gothic","Noto Sans KR","Microsoft YaHei",system-ui,sans-serif;margin:46px 0 10px;padding-top:14px;border-top:1px solid var(--rule)}
h3{font-size:17px;margin:26px 0 4px}
p,li{margin:.6em 0}ul,ol{padding-left:1.3em}
a{color:var(--link)}
.key{list-style:none;padding:0;margin:10px 0 6px}
.key li{margin:0;padding:10px 0 10px 14px;border-top:1px solid var(--rule);border-left:3px solid var(--ink)}
.key li:last-child{border-bottom:1px solid var(--rule)}
.legend-compact{font-size:13.5px;color:var(--muted);line-height:1.6;margin:10px 0 0;padding:8px 12px;background:#f3f4f7}
.legend-compact b{color:var(--ink)}
.tag{display:inline-block;font-size:11px;font-weight:700;letter-spacing:.03em;padding:0 6px;border:1px solid var(--ink);margin-right:6px;vertical-align:1px;line-height:1.6}
p.inf{background:var(--tint);padding:8px 12px;border-left:4px solid var(--accent)}
p.inf .tag{border-color:var(--accent);color:var(--accent)}
p.est{border-left:4px solid var(--muted);padding-left:12px}
p.gap{border-left:4px dashed var(--muted);padding-left:12px;color:#2c3038}
.fig{overflow-wrap:anywhere}
a.src{font-size:10px;vertical-align:super;line-height:0;margin-left:2px;text-decoration:none;color:var(--muted);border-bottom:1px dotted var(--muted);white-space:nowrap}
a.src:hover,a.src:focus{color:var(--link)}
.calc{border-bottom:2px solid var(--accent);font-weight:600}
figure.chart{margin:22px 0;background:var(--card);border:1px solid var(--rule);padding:14px 14px 8px;break-inside:avoid}
figure.chart.hero{margin:14px 0 0}
figcaption b{display:block;font-size:16px}figcaption span{display:block;font-size:13px;color:var(--muted);line-height:1.5;margin:2px 0 6px}
figure svg{width:100%;max-width:640px;height:auto;display:block;margin:0 auto;overflow:visible}
.legend{display:flex;flex-wrap:wrap;gap:2px 14px;font-size:12.5px;margin:2px 0 4px}
.lg i{display:inline-block;width:11px;height:11px;margin-right:5px;vertical-align:-1px}
.hatchsw{background:repeating-linear-gradient(45deg,#fff 0 2px,#666 2px 4px);border:1px solid #666}
svg text{font-family:inherit;fill:var(--ink)}
svg .ax{font-size:11.5px;fill:var(--muted)}svg .vl{font-size:12px;font-weight:600}svg .vw{font-size:12px;fill:#fff;font-weight:700}svg .pt{font-size:12.5px;font-weight:700}
svg .halo{paint-order:stroke;stroke:#fff;stroke-width:4px;stroke-linejoin:round}
.mark{cursor:pointer;outline:none}.mark:hover,.mark:focus{stroke:var(--ink)!important;stroke-width:2.2!important}
details{font-size:13px;margin-top:6px}summary{cursor:pointer;color:var(--muted)}
details.srcall{font-size:14px;margin:12px 0}details.srcall>summary{font-weight:700;color:var(--ink);padding:8px 0}
table{border-collapse:collapse;width:100%;font-size:14px;line-height:1.5}
th,td{border-bottom:1px solid var(--rule);padding:6px 8px;text-align:left;vertical-align:top}th{font-size:12.5px;color:var(--muted);font-weight:600}
td.n{text-align:right;font-variant-numeric:tabular-nums lining-nums;white-space:nowrap}
.tw{overflow-x:auto;margin:14px 0}.small{font-size:13px}.all td,.all th{padding:4px 6px}
.more{font-size:11px;color:var(--muted)}small{color:var(--muted)}
.scen td:first-child,.chain td:first-child{font-weight:700;white-space:nowrap}
table.scen{min-width:720px}table.chain{min-width:600px}table.pred{min-width:680px}
#tip{position:fixed;z-index:9;pointer-events:none;background:var(--ink);color:#fff;font-size:13px;line-height:1.45;padding:6px 9px;max-width:290px;display:none}
footer{margin-top:60px;padding-top:12px;border-top:1px solid var(--rule);font-size:13px;color:var(--muted)}
.onepage{font-size:15.5px;line-height:1.7}.onepage h2{font-size:19px;margin:20px 0 6px}
@media(max-width:560px){body{font-size:16px}h1{font-size:26px}h2{font-size:21px}.answer{font-size:21px}}
@media print{body{background:#fff;font-size:11pt}nav,details:not(.srcall),#tip{display:none}.wrap{max-width:none;padding:0}
figure.chart{border:1px solid #bbb}a{color:inherit;text-decoration:none}a.src{color:#444}h2{break-after:avoid}.tw{overflow:visible}
details.srcall>summary{display:none}details.srcall::details-content{content-visibility:visible;display:block}
.answer{font-size:17pt}
@page{size:A4;margin:12mm}
.onepage{font-size:8.6pt;line-height:1.38}.onepage h2{font-size:10.5pt;margin:7px 0 2px;padding-top:4px}.onepage p,.onepage li{margin:2px 0}.onepage .key{margin:6px 0}.onepage table{font-size:8.4pt}.onepage td,.onepage th{padding:2px 5px}
header.top{padding:4px 0 4px}h1{font-size:19pt}.sub{font-size:9pt}.byline{margin-top:2px}}
"""

JS = """(function(){var t=document.createElement('div');t.id='tip';document.body.appendChild(t);
function show(e){var el=e.target.closest('.mark');if(!el)return;t.textContent=el.getAttribute('data-tip');t.style.display='block';mv(e,el)}
function mv(e,el){var x=e.clientX,y=e.clientY;if(!x&&el){var b=el.getBoundingClientRect();x=b.left+b.width/2;y=b.top}
var w=t.offsetWidth;t.style.left=Math.max(6,Math.min(innerWidth-w-6,x+12))+'px';t.style.top=Math.max(6,y-t.offsetHeight-12)+'px'}
function hide(){t.style.display='none'}
document.addEventListener('mouseover',show);document.addEventListener('mousemove',function(e){if(t.style.display==='block')mv(e,e.target.closest('.mark'))});
document.addEventListener('mouseout',function(e){if(e.target.closest('.mark'))hide()});
document.addEventListener('focusin',show);document.addEventListener('focusout',hide);
document.addEventListener('touchstart',function(e){var el=e.target.closest&&e.target.closest('.mark');if(el){t.textContent=el.getAttribute('data-tip');t.style.display='block';var b=el.getBoundingClientRect();t.style.left=Math.max(6,Math.min(innerWidth-t.offsetWidth-6,b.left))+'px';t.style.top=Math.max(6,b.top-t.offsetHeight-8)+'px'}else hide()},{passive:true});
window.addEventListener('beforeprint',function(){document.querySelectorAll('details.srcall').forEach(function(d){d.setAttribute('data-was',d.open?'1':'0');d.open=true})});
window.addEventListener('afterprint',function(){document.querySelectorAll('details.srcall').forEach(function(d){d.open=d.getAttribute('data-was')==='1'})});
})();"""


def page(lang, fname, body):
    u = UI[lang]
    cur = ' aria-current="page"'
    nav = "".join(f'<a href="{h}"{cur if h == fname else ""}>{html.escape(t)}</a>' for h, t in u["nav"])
    return f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(u["title"])}</title><meta name="description" content="{html.escape(u["sub"])}">
<link rel="icon" href="data:,"><link rel="stylesheet" href="style.css"></head><body><div class="wrap">
<header class="top"><nav>{nav}</nav><h1>{html.escape(u["title"])}</h1><p class="sub">{html.escape(u["sub"])}</p>
<div class="byline">DWLDW &middot; {html.escape(u["byline"])}</div></header>
{body}
<footer>{html.escape(u["footer"])} MIT</footer></div><script src="app.js"></script></body></html>"""


def main():
    DOCS.mkdir(exist_ok=True)
    (DOCS / "data").mkdir(exist_ok=True)
    (DOCS / "style.css").write_text(CSS.strip() + "\n", encoding="utf-8")
    (DOCS / "app.js").write_text(JS + "\n", encoding="utf-8")
    pages = {"ko": "index.html", "en": "en.html", "zh": "zh.html"}
    for lang, fname in pages.items():
        frag = (CONTENT / f"{lang}.html").read_text(encoding="utf-8")
        body = render(frag, lang)
        (DOCS / fname).write_text(page(lang, fname, body), encoding="utf-8")
    # field check form is static
    ff = (CONTENT / "field-check.html").read_text(encoding="utf-8")
    (DOCS / "field-check.html").write_text(ff, encoding="utf-8")
    for f in DATA.glob("*.csv"):
        shutil.copy(f, DOCS / "data" / f.name)
    # one manifest: charts from the Korean build are identical in values to the others; keep all languages
    MAN["charts"] = CHARTS
    (DOCS / "data" / "chart_manifest.json").write_text(json.dumps(MAN, ensure_ascii=False, indent=1), encoding="utf-8")
    (DOCS / "data" / "index.html").write_text(
        "<!doctype html><meta charset=utf-8><title>data</title><body style='font:16px system-ui;max-width:640px;margin:2em auto;padding:0 1em'>"
        "<h1>Data files</h1><ul>" + "".join(f'<li><a href="{f.name}">{f.name}</a></li>' for f in sorted(DATA.glob("*.csv"))) +
        "</ul><p><a href='../en.html'>Back to the report</a></p>", encoding="utf-8")
    print("built", ", ".join(pages.values()), "+ field-check.html;", sum(len(c["points"]) for c in CHARTS.values()), "chart points")


if __name__ == "__main__":
    main()
