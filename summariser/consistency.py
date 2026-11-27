"""Consistency test: ask the same thing several times (temperature > 0) and see if the answer stays the same.

uv run python -m summariser.consistency --versions v1 v2 --runs 3 --limit 10
"""

import argparse
from statistics import mean

from dotenv import load_dotenv

from summariser.checks import check
from summariser.data import RESULTS, load_companies
from summariser.generate import summarise
from summariser.llm import PROVIDERS


def main() -> None:
    load_dotenv()
    ap = argparse.ArgumentParser()
    ap.add_argument("--versions", nargs="+", default=["v1", "v2"])
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--limit", type=int, default=8)
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--provider", default="groq", choices=sorted(PROVIDERS))
    ap.add_argument("--model", default=None)
    args = ap.parse_args()

    # Spread the sample over the file so it has red, amber and green companies.
    companies = load_companies()
    step = max(1, len(companies) // args.limit)
    sample = companies[::step][: args.limit]

    md = [
        "## Consistency test",
        "",
        f"{len(sample)} companies, each summarised {args.runs} times at temperature {args.temperature}.",
        "",
        "| | " + " | ".join(args.versions) + " |",
        "|---|" + "---|" * len(args.versions),
    ]
    rows: dict[str, dict] = {}
    for v in args.versions:
        same_rating, recall, bad_nums = 0, [], []
        for c in sample:
            ratings = []
            for k in range(args.runs):
                text, _ = summarise(c, v, args.provider, args.model, temperature=args.temperature, sample=k + 1)
                r = check(text, c)
                ratings.append(r["rating"])
                recall.append(1 - len(r["flags_missed"]) / r["flags"] if r["flags"] else 1)
                bad_nums.append(len(r["unverified_numbers"]))
            same_rating += len(set(ratings)) == 1
            print(f"  {v} {c['registrationNumber']}: {ratings}", flush=True)
        rows[v] = {
            "same": f"{same_rating} / {len(sample)}",
            "recall_min": f"{100 * min(recall):.0f}%",
            "recall_avg": f"{100 * mean(recall):.0f}%",
            "bad": f"{mean(bad_nums):.2f}",
        }
    md += [
        "| Same traffic light in every run | " + " | ".join(rows[v]["same"] for v in args.versions) + " |",
        "| Flag recall, average | " + " | ".join(rows[v]["recall_avg"] for v in args.versions) + " |",
        "| Flag recall, worst run | " + " | ".join(rows[v]["recall_min"] for v in args.versions) + " |",
        "| Untraceable numbers per summary | " + " | ".join(rows[v]["bad"] for v in args.versions) + " |",
    ]
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "consistency.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
