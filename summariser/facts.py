"""Turn one raw company record into a small set of facts, computed in Python so they are always correct.

The LLM never does arithmetic: every number it may use is computed here first.
"""

from collections import Counter
from datetime import date

AS_OF = date(2025, 12, 31)  # the records are "as of 31 December 2025"


def _d(s: str) -> date:
    return date.fromisoformat(s)


def months_between(start: date, end: date) -> int:
    return (end.year - start.year) * 12 + (end.month - start.month)


def rm(n: float) -> str:
    """Money in a short, readable form: RM 13.0m, RM 850k, RM 900."""
    sign = "-" if n < 0 else ""
    n = abs(n)
    if n >= 1_000_000:
        return f"{sign}RM {n / 1_000_000:.1f}m"
    if n >= 1_000:
        return f"{sign}RM {n / 1_000:.0f}k"
    return f"{sign}RM {n:,.0f}"


def pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def _people(c: dict) -> dict:
    rel = c["relationships"]
    directors = rel["directors"]
    shareholders = rel["shareholders"]
    director_names = {d["name"] for d in directors}
    recent = [d for d in directors if months_between(_d(d["appointedOn"]), AS_OF) < 12]
    largest = max(shareholders, key=lambda s: s["percentage"]) if shareholders else None
    return {
        "directors": len(directors),
        "directors_appointed_last_12_months": len(recent),
        "shareholders": len(shareholders),
        "corporate_shareholders": [
            {"name": s["name"], "percentage": s["percentage"], "incorporated_in": s.get("incorporatedIn")}
            for s in shareholders
            if s["type"] == "company"
        ],
        "largest_shareholder": (
            {"name": largest["name"], "percentage": largest["percentage"], "type": largest["type"]} if largest else None
        ),
        "held_by_directors_pct": round(sum(s["percentage"] for s in shareholders if s["name"] in director_names), 2),
    }


def _financials(c: dict) -> dict | None:
    years = sorted(c["financials"]["years"], key=lambda y: y["financialYear"])
    if not years:
        return None
    first, last = years[0], years[-1]
    fy = [y["financialYear"] for y in years]
    s = last["statements"]
    ratios = last["ratiosAndMetrics"]
    equity = s["totalEquity"]

    revenue = {y["financialYear"]: y["statements"]["revenue"] for y in years}
    profit = {y["financialYear"]: y["statements"]["profitAfterTax"] for y in years}

    prev = next((y for y in years if y["financialYear"] == last["financialYear"] - 1), None)
    rev_change_latest = (
        (s["revenue"] - prev["statements"]["revenue"]) / prev["statements"]["revenue"]
        if prev and prev["statements"]["revenue"]
        else None
    )
    rev_change_total = (
        (s["revenue"] - first["statements"]["revenue"]) / first["statements"]["revenue"]
        if len(years) > 1 and first["statements"]["revenue"]
        else None
    )
    firms = [y["audit"]["firm"] for y in years]

    return {
        "years": fy,
        "missing_years": [y for y in range(fy[0], fy[-1] + 1) if y not in fy],
        "latest_year": last["financialYear"],
        "latest_year_end": last["financialYearEnd"],
        "months_since_latest_year_end": months_between(_d(last["financialYearEnd"]), AS_OF),
        "revenue": revenue,
        "revenue_change_latest_year": rev_change_latest,
        "revenue_change_first_to_latest": rev_change_total,
        "profit_after_tax": profit,
        "loss_years": [y for y, p in profit.items() if p < 0],
        "net_margin_latest": ratios["profitability"]["netProfitMargin"],
        "total_equity_latest": equity,
        "negative_equity": equity < 0,
        # leverageRatio in the data is total liabilities / equity. It means nothing when equity is negative.
        "debt_to_equity_latest": ratios["capitalStructure"]["leverageRatio"] if equity > 0 else None,
        "current_ratio_latest": round(s["currentAssets"] / s["currentLiabilities"], 2) if s["currentLiabilities"] else None,
        "interest_coverage_latest": ratios["capitalStructure"]["interestCoverageRatio"],
        "operating_cash_flow_latest": s["operatingCashFlow"],
        "borrowings_latest": s["borrowings"],
        "cash_latest": s["cash"],
        "audit": [{"year": y["financialYear"], "firm": y["audit"]["firm"], "opinion": y["audit"]["opinion"]} for y in years],
        "non_clean_opinions": [
            {"year": y["financialYear"], "opinion": y["audit"]["opinion"]}
            for y in years
            if y["audit"]["opinion"] != "Unqualified"
        ],
        "auditor_changed": len(set(firms)) > 1,
    }


def _litigation(c: dict) -> dict:
    cases = c["litigation"]["cases"]
    d = [k for k in cases if k["role"] == "defendant"]
    p = [k for k in cases if k["role"] == "plaintiff"]
    wup = [k for k in d if k["caseType"] == "Winding-up petition"]
    other_d = [k for k in d if k["caseType"] != "Winding-up petition"]
    return {
        "total": len(cases),
        "as_defendant": {
            "total": len(d),
            "pending": sum(k["status"] == "Pending" for k in other_d),
            "pending_claims": sum(k["claimAmount"] for k in other_d if k["status"] == "Pending"),
            "judgments_against": sum(k["status"] == "Judgment entered" for k in other_d),
            "judgment_claims": sum(k["claimAmount"] for k in other_d if k["status"] == "Judgment entered"),
            "types": dict(Counter(k["caseType"] for k in d)),
            "winding_up_petitions": [
                {"status": k["status"], "filed_on": k["filedOn"], "claim": k["claimAmount"], "court": k["court"]}
                for k in sorted(wup, key=lambda k: k["filedOn"])
            ],
        },
        "as_plaintiff": {
            "total": len(p),
            "pending": sum(k["status"] == "Pending" for k in p),
            "types": dict(Counter(k["caseType"] for k in p)),
        },
    }


def build_facts(c: dict) -> dict:
    p = c["profile"]
    inc = _d(p["incorporationDate"])
    return {
        "registrationNumber": c["registrationNumber"],
        "name": p["companyName"],
        "industry": p["industry"],
        "state": p["state"],
        "business": p["natureOfBusiness"],
        "status": p["status"],
        "incorporated": p["incorporationDate"],
        "age_years": months_between(inc, AS_OF) // 12,
        "share_capital": p["shareCapital"],
        "former_names": [
            {"name": f["name"], "changed_on": f["changedOn"], "months_ago": months_between(_d(f["changedOn"]), AS_OF)}
            for f in p["formerNames"]
        ],
        "people": _people(c),
        "financials": _financials(c),
        "litigation": _litigation(c),
    }


def facts_text(f: dict) -> str:
    """The facts as short plain text, ready for a prompt. Every number here is pre-computed and pre-formatted."""
    out = [
        f"Company: {f['name']} ({f['registrationNumber']})",
        f"Industry: {f['industry']}, {f['state']}. Business: {f['business']}",
        f"Status: {f['status']}. Incorporated {f['incorporated']} ({f['age_years']} years old).",
    ]
    for n in f["former_names"]:
        out.append(f"Former name: {n['name']} (changed {n['changed_on']}, {n['months_ago']} month(s) before the record date)")

    pe = f["people"]
    line = f"People: {pe['directors']} directors"
    if pe["directors_appointed_last_12_months"]:
        line += f" ({pe['directors_appointed_last_12_months']} appointed in the last 12 months)"
    line += f"; {pe['shareholders']} shareholders; directors hold {pe['held_by_directors_pct']:g}% of shares."
    out.append(line)
    for s in pe["corporate_shareholders"]:
        out.append(
            f"Parent/corporate shareholder: {s['name']} holds {s['percentage']:g}% (incorporated in {s['incorporated_in']})."
        )

    fi = f["financials"]
    if fi is None:
        out.append("Financials: NO financial statements on record.")
    else:
        out.append(
            f"Financial years on record: {', '.join(f'FY{y}' for y in fi['years'])}"
            + (f" (missing: {', '.join(f'FY{y}' for y in fi['missing_years'])})" if fi["missing_years"] else "")
            + f". Latest year ended {fi['latest_year_end']}, {fi['months_since_latest_year_end']} months before the record date."
        )
        out.append("Revenue: " + ", ".join(f"FY{y} {rm(v)}" for y, v in fi["revenue"].items()))
        if fi["revenue_change_first_to_latest"] is not None:
            out.append(
                f"Revenue change, FY{fi['years'][0]} to FY{fi['latest_year']}: {pct(fi['revenue_change_first_to_latest'])}"
            )
        if fi["revenue_change_latest_year"] is not None:
            out.append(f"Revenue change in the latest year: {pct(fi['revenue_change_latest_year'])}")
        out.append("Profit after tax: " + ", ".join(f"FY{y} {rm(v)}" for y, v in fi["profit_after_tax"].items()))
        if fi["net_margin_latest"] is not None:
            out.append(f"Net margin (latest): {pct(fi['net_margin_latest'])}")
        out.append(f"Total equity (latest): {rm(fi['total_equity_latest'])}" + (" (NEGATIVE)" if fi["negative_equity"] else ""))
        if fi["debt_to_equity_latest"] is not None:
            out.append(f"Liabilities to equity (latest): {fi['debt_to_equity_latest']:.2f}x")
        else:
            out.append("Liabilities to equity: not meaningful because equity is negative.")
        if fi["current_ratio_latest"] is not None:
            out.append(f"Current ratio (latest): {fi['current_ratio_latest']:.2f}")
        if fi["interest_coverage_latest"] is not None:
            out.append(f"Interest coverage (latest): {fi['interest_coverage_latest']:.2f}x")
        out.append(f"Operating cash flow (latest): {rm(fi['operating_cash_flow_latest'])}")
        out.append(f"Borrowings (latest): {rm(fi['borrowings_latest'])}; cash (latest): {rm(fi['cash_latest'])}")
        out.append("Audit: " + "; ".join(f"FY{a['year']} {a['firm']}, {a['opinion']}" for a in fi["audit"]))

    li = f["litigation"]
    if not li["total"]:
        out.append("Court cases: none on record.")
    else:
        d, p = li["as_defendant"], li["as_plaintiff"]
        if d["total"]:
            line = f"Court cases AGAINST the company (defendant): {d['total']}"
            if d["pending"]:
                line += f"; {d['pending']} pending, {rm(d['pending_claims'])} claimed"
            if d["judgments_against"]:
                line += f"; {d['judgments_against']} judgments entered against it, {rm(d['judgment_claims'])} claimed"
            line += ". Types: " + ", ".join(f"{k} x{v}" for k, v in d["types"].items())
            out.append(line)
            for w in d["winding_up_petitions"]:
                out.append(f"Winding-up petition against the company: filed {w['filed_on']}, {w['status']}, {rm(w['claim'])}")
        if p["total"]:
            out.append(
                f"Court cases BY the company (plaintiff): {p['total']}, {p['pending']} pending. Types: "
                + ", ".join(f"{k} x{v}" for k, v in p["types"].items())
            )
    return "\n".join(out)
