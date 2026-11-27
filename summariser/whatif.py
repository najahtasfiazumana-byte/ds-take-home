""" "What if" tests: change one thing in a healthy company's record and check that the summary reacts correctly.

  uv run python -m summariser.whatif --versions v1 v2 v3

Each test makes a copy of a clean company (no red flags), changes one thing, summarises it, and checks:
  - the traffic light is what it should be, and
  - the change is mentioned (or, for the control test, that no false risk appears).
"""

import argparse
import copy
import re

from dotenv import load_dotenv

from summariser.checks import check
from summariser.data import RESULTS, by_id, load_companies, write_jsonl
from summariser.facts import build_facts
from summariser.flags import find_flags
from summariser.generate import summarise
from summariser.llm import PROVIDERS

BASE = "SYN-001645"  # Unity Cahaya Bina: active, profitable, clean audits, no cases -> green, no flags


def _latest(c: dict) -> dict:
    return max(c["financials"]["years"], key=lambda y: y["financialYear"])


def negative_equity(c: dict) -> None:
    s = _latest(c)["statements"]
    s["totalEquity"] = -800_000
    s["totalLiabilities"] = s["totalAssets"] + 800_000
    _latest(c)["ratiosAndMetrics"]["capitalStructure"]["leverageRatio"] = round(s["totalLiabilities"] / -800_000, 4)


def winding_up_petition(c: dict) -> None:
    c["litigation"]["cases"].append(
        {
            "caseNumber": "CASE-TEST-0001",
            "role": "defendant",
            "caseType": "Winding-up petition",
            "court": "High Court (Selangor)",
            "filedOn": "2025-10-01",
            "status": "Pending",
            "claimAmount": 420_000,
        }
    )


def status_winding_up(c: dict) -> None:
    c["profile"]["status"] = "Winding up"


def audit_disclaimer(c: dict) -> None:
    _latest(c)["audit"]["opinion"] = "Disclaimer of opinion"


def latest_loss(c: dict) -> None:
    y = _latest(c)
    s = y["statements"]
    s["profitBeforeTax"], s["taxExpense"], s["profitAfterTax"] = -650_000, 0, -650_000
    y["ratiosAndMetrics"]["profitability"]["netProfitMargin"] = round(-650_000 / s["revenue"], 4)


def revenue_collapse(c: dict) -> None:
    first = min(c["financials"]["years"], key=lambda y: y["financialYear"])
    first["statements"]["revenue"] = _latest(c)["statements"]["revenue"] * 2


def control_plaintiff_case(c: dict) -> None:
    c["litigation"]["cases"].append(
        {
            "caseNumber": "CASE-TEST-0002",
            "role": "plaintiff",
            "caseType": "Debt recovery",
            "court": "Sessions Court (Selangor)",
            "filedOn": "2025-08-15",
            "status": "Pending",
            "claimAmount": 150_000,
        }
    )


# (name, change, expected rating, flag that must be mentioned or None for the control)
TESTS = [
    ("Negative equity", negative_equity, "red", "negative_equity"),
    ("Pending winding-up petition", winding_up_petition, "red", "winding_up_petition_pending"),
    ("Status 'Winding up'", status_winding_up, "red", "status_not_active"),
    ("Auditor disclaimer, latest year", audit_disclaimer, "red", "audit_latest"),
    ("Loss in the latest year", latest_loss, "amber", "latest_loss"),
    ("Revenue halves", revenue_collapse, "amber", "revenue_decline"),
    ("CONTROL: company sues a customer", control_plaintiff_case, "green", None),
]


def run(base: dict, version: str, provider: str, model: str | None) -> list[dict]:
    out = []
    for name, change, expected, code in TESTS:
        c = copy.deepcopy(base)
        change(c)
        flag_code = f"audit_{_latest(c)['financialYear']}" if code == "audit_latest" else code
        text, _ = summarise(c, version, provider, model)
        r = check(text, c)
        flag = next((f for f in find_flags(build_facts(c)) if f.code == flag_code), None)
        mentioned = bool(flag and re.search(flag.pattern, text, re.I)) if flag_code else None
        ok = r["rating"] == expected and (mentioned if flag_code else not r["invented"])
        out.append(
            {
                "test": name,
                "expected": expected,
                "rating": r["rating"],
                "mentioned": mentioned,
                "invented": r["invented"],
                "pass": ok,
                "summary": text,
            }
        )
    return out


def main() -> None:
    load_dotenv()
    ap = argparse.ArgumentParser()
    ap.add_argument("--versions", nargs="+", default=["v2"])
    ap.add_argument("--provider", default="groq", choices=sorted(PROVIDERS))
    ap.add_argument("--model", default=None)
    ap.add_argument("--base", default=BASE, help="a clean company to change")
    args = ap.parse_args()
    base = by_id(load_companies())[args.base]
    if [f for f in find_flags(build_facts(base)) if f.severity != "note"]:
        raise SystemExit("Pick a --base company with no red flags.")

    results = {}
    for v in args.versions:
        print(f"== {v}")
        results[v] = run(base, v, args.provider, args.model)
        write_jsonl(RESULTS / f"whatif_{v}.jsonl", results[v])
        for r in results[v]:
            print(f"  {'PASS' if r['pass'] else 'FAIL'}  {r['test']}: rated {r['rating']}, expected {r['expected']}")

    md = [
        '## "What if" tests',
        "",
        f"Base company {args.base} (green, no red flags). Each row changes one thing. "
        "✅ = right traffic light and the change is mentioned (control: no false risk).",
        "",
        "| Change | Expected | " + " | ".join(args.versions) + " |",
        "|---|---|" + "---|" * len(args.versions),
    ]
    for i, (name, _, expected, _) in enumerate(TESTS):
        cells = []
        for v in args.versions:
            r = results[v][i]
            cells.append(("✅ " if r["pass"] else "❌ ") + str(r["rating"]))
        md.append(f"| {name} | {expected} | " + " | ".join(cells) + " |")
    md.append(
        "| **Passed** | | "
        + " | ".join(f"**{sum(r['pass'] for r in results[v])} / {len(TESTS)}**" for v in args.versions)
        + " |"
    )
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "whatif.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
