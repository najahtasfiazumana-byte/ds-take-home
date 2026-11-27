"""Score every summaries/<version>.jsonl and write results/RESULTS.md.

uv run python -m summariser.evaluate
uv run python -m summariser.evaluate --versions v1 v2
"""

import argparse
import csv
import json
from collections import Counter
from statistics import mean

from summariser.checks import MAX_WORDS, check
from summariser.data import EVAL, RESULTS, SUMMARIES, by_id, load_companies, read_jsonl


def _pct(a: float, b: float) -> str:
    return "–" if not b else f"{100 * a / b:.0f}%"


def load_labels() -> dict[str, str]:
    path = EVAL / "labels.csv"
    if not path.exists():
        return {}
    short = {"r": "red", "a": "amber", "y": "amber", "yellow": "amber", "g": "green"}  # one letter is enough
    out = {}
    with path.open(encoding="utf-8-sig") as f:  # utf-8-sig: also reads files saved by Excel
        for r in csv.DictReader(f):
            v = (r.get("my_rating") or "").strip().lower()
            v = short.get(v, v)
            if v in ("red", "amber", "green"):
                out[r["registrationNumber"].strip()] = v
    return out


def score_version(name: str, companies: dict[str, dict], labels: dict[str, str]) -> tuple[dict, list[dict]]:
    rows = [
        check(r["summary"], companies[r["registrationNumber"]])
        for r in read_jsonl(SUMMARIES / f"{name}.jsonl")
        if r["registrationNumber"] in companies
    ]
    n = len(rows)
    nums = sum(r["numbers"] for r in rows)
    bad = sum(len(r["unverified_numbers"]) for r in rows)
    flags = sum(r["flags"] for r in rows)
    missed = sum(len(r["flags_missed"]) for r in rows)
    high = sum(r["high_flags"] for r in rows)
    high_missed = sum(len(r["high_missed"]) for r in rows)
    rated = [r for r in rows if r["rating"]]
    reds = [r for r in rows if r["rules_rating"] == "red"]
    labelled = [r for r in rows if r["registrationNumber"] in labels]
    run_file = RESULTS / f"run_{name}.json"
    run = json.loads(run_file.read_text()) if run_file.exists() else {}
    m = {
        "version": name,
        "model": run.get("model") or ("none (template)" if name.startswith("v0") else "?"),
        "companies": n,
        "avg_words": f"{mean(r['words'] for r in rows):.0f}" if rows else "–",
        "over_limit": f"{sum(r['too_long'] for r in rows)} / {n}",
        "numbers_traceable": f"{_pct(nums - bad, nums)} ({nums - bad}/{nums})",
        "summaries_with_untraceable_number": f"{sum(bool(r['unverified_numbers']) for r in rows)} / {n}",
        "flag_recall": f"{_pct(flags - missed, flags)} ({flags - missed}/{flags})",
        "high_flag_recall": f"{_pct(high - high_missed, high)} ({high - high_missed}/{high})",
        "summaries_with_invented_risk": f"{sum(bool(r['invented']) for r in rows)} / {n}",
        "rating_given": f"{len(rated)} / {n}",
        "rating_matches_rules": _pct(sum(r["rating"] == r["rules_rating"] for r in rows), n),
        "red_companies_not_rated_red": f"{sum(r['rating'] != 'red' for r in reds)} / {len(reds)}",
        "rating_matches_my_labels": (
            f"{_pct(sum(r['rating'] == labels[r['registrationNumber']] for r in labelled), len(labelled))} (n={len(labelled)})"
        )
        if labelled
        else "no labels yet",
        "tokens_total": run.get("total_tokens", "–"),
        "tokens_per_company": round(run["total_tokens"] / n) if run.get("total_tokens") and n else "–",
    }
    return m, rows


LABELS = {
    "model": "Model",
    "companies": "Companies",
    "avg_words": "Average words",
    "over_limit": f"Over {MAX_WORDS} words",
    "numbers_traceable": "Numbers traceable to the record",
    "summaries_with_untraceable_number": "Summaries with an untraceable number",
    "flag_recall": "Red flags mentioned (recall)",
    "high_flag_recall": "HIGH red flags mentioned",
    "summaries_with_invented_risk": "Summaries with an invented risk",
    "rating_given": "Traffic light given",
    "rating_matches_rules": "Traffic light matches the rules",
    "red_companies_not_rated_red": "Red companies NOT rated red",
    "rating_matches_my_labels": "Traffic light matches my labels",
    "tokens_total": "Tokens used",
    "tokens_per_company": "Tokens per company",
}


def user_test_section() -> list[str]:
    path = EVAL / "user_test.csv"
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        rows = [
            r for r in csv.DictReader(f) if r.get("seconds_summary", "").strip() and r.get("seconds_full_record", "").strip()
        ]
    if not rows:
        return []
    same = sum(r["decision_summary"].strip().lower() == r["decision_full_record"].strip().lower() for r in rows)
    t_full = mean(float(r["seconds_full_record"]) for r in rows)
    t_sum = mean(float(r["seconds_summary"]) for r in rows)
    people = len({r["participant"] for r in rows})
    return [
        "## User test",
        "",
        f"{people} people, {len(rows)} company decisions.",
        "",
        "| | Full record | Summary only |",
        "|---|---|---|",
        f"| Average time to decide | {t_full:.0f} s | {t_sum:.0f} s |",
        f"| Same decision as with the full record | – | {same} / {len(rows)} |",
        "",
    ]


def examples(name: str, rows: list[dict], limit: int = 6) -> list[str]:
    out = [f"### {name}", ""]
    items = []
    for r in rows:
        reg = r["registrationNumber"]
        if r["unverified_numbers"]:
            items.append(f"- {reg}: untraceable number(s) {', '.join(repr(x) for x in r['unverified_numbers'][:4])}")
        if r["high_missed"]:
            items.append(f"- {reg}: missed HIGH flag(s) {', '.join(r['high_missed'])}")
        elif r["flags_missed"]:
            items.append(f"- {reg}: missed flag(s) {', '.join(r['flags_missed'])}")
        if r["invented"]:
            items.append(f"- {reg}: invented risk: {'; '.join(r['invented'])}")
        if r["rating"] != r["rules_rating"]:
            items.append(f"- {reg}: rated {r['rating']}, rules say {r['rules_rating']}")
    missed_codes = Counter(code for r in rows for code in r["flags_missed"])
    out += items[:limit] or ["- nothing caught"]
    if len(items) > limit:
        out.append(f"- ... and {len(items) - limit} more (see per_company_{name}.csv)")
    if missed_codes:
        out += ["", "Most often missed flags: " + ", ".join(f"{k} ({v})" for k, v in missed_codes.most_common(5))]
    return [*out, ""]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--versions", nargs="*", help="default: every file in summaries/")
    args = ap.parse_args()
    names = args.versions or sorted(p.stem for p in SUMMARIES.glob("*.jsonl"))
    companies = by_id(load_companies())
    labels = load_labels()
    RESULTS.mkdir(exist_ok=True)

    metrics, all_rows = [], {}
    for name in names:
        m, rows = score_version(name, companies, labels)
        metrics.append(m)
        all_rows[name] = rows
        with (RESULTS / f"per_company_{name}.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["registrationNumber"])
            w.writeheader()
            for r in rows:
                w.writerow({k: ("; ".join(v) if isinstance(v, list) else v) for k, v in r.items()})

    md = ["# Results", "", "Made by `just evaluate`. Every check is automatic and uses no AI (see `summariser/checks.py`).", ""]
    md += ["| Check | " + " | ".join(m["version"] for m in metrics) + " |", "|---|" + "---|" * len(metrics)]
    md += [f"| {label} | " + " | ".join(str(m[k]) for m in metrics) + " |" for k, label in LABELS.items()]
    md += ["", *user_test_section()]
    md += ["## What the checks caught", ""]
    for name in names:
        md += examples(name, all_rows[name])
    for extra in ("whatif.md", "consistency.md"):
        if (RESULTS / extra).exists():
            md += ["", (RESULTS / extra).read_text(encoding="utf-8")]
    (RESULTS / "RESULTS.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md[: 6 + len(LABELS)]))
    print("\nFull report: results/RESULTS.md")


if __name__ == "__main__":
    main()
