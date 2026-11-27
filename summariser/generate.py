"""Write summaries for one version.

uv run python -m summariser.generate --version v2
uv run python -m summariser.generate --version v2 --limit 5                 # try on 5 companies first
uv run python -m summariser.generate --version v2 --provider gemini --out v2-gemini
"""

import argparse
import json
import time

from dotenv import load_dotenv

from summariser.data import RESULTS, SUMMARIES, load_companies, write_jsonl
from summariser.llm import PROVIDERS, chat
from summariser.versions import FINISH, MESSAGES, v0


def summarise(
    company: dict, version: str, provider: str, model: str | None, temperature: float = 0.0, sample: int = 0
) -> tuple[str, dict]:
    if version == "v0":
        return v0(company), {"total_tokens": 0}
    r = chat(
        MESSAGES[version](company),
        provider=provider,
        model=model,
        temperature=temperature,
        sample=sample,
        tag=f"{version}:{company['registrationNumber']}",
    )
    text = FINISH[version](company, r["text"]) if version in FINISH else r["text"]
    return text, {**r["usage"], "cached": r["cached"], "model": r["model"]}


def main() -> None:
    load_dotenv()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", required=True, choices=["v0", "v1", "v2", "v3"])
    ap.add_argument("--provider", default="groq", choices=sorted(PROVIDERS))
    ap.add_argument("--model", default=None, help="override the provider's default model")
    ap.add_argument("--out", default=None, help="name of the summaries file (default: the version)")
    ap.add_argument("--limit", type=int, default=None, help="only the first N companies")
    ap.add_argument("--ids", nargs="*", default=None, help="only these registration numbers")
    args = ap.parse_args()

    companies = load_companies()
    if args.ids:
        companies = [c for c in companies if c["registrationNumber"] in set(args.ids)]
    if args.limit:
        companies = companies[: args.limit]
    out = args.out or args.version

    rows, usage, started = [], [], time.time()
    for i, c in enumerate(companies, 1):
        text, u = summarise(c, args.version, args.provider, args.model)
        rows.append({"registrationNumber": c["registrationNumber"], "summary": text})
        usage.append({"registrationNumber": c["registrationNumber"], **u})
        tag = "cached" if u.get("cached") else f"{u.get('total_tokens')} tokens"
        print(f"[{i}/{len(companies)}] {c['registrationNumber']} {tag}", flush=True)
        write_jsonl(SUMMARIES / f"{out}.jsonl", rows)  # save as we go, so a crash loses nothing

    meta = {
        "version": args.version,
        "provider": None if args.version == "v0" else args.provider,
        "model": None if args.version == "v0" else (usage[0].get("model") if usage else args.model),
        "companies": len(rows),
        "new_calls": sum(1 for u in usage if u.get("cached") is False),
        "total_tokens": sum((u.get("total_tokens") or 0) for u in usage),
        "seconds": round(time.time() - started, 1),
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"run_{out}.json").write_text(json.dumps({**meta, "per_company": usage}, indent=1), encoding="utf-8")
    print(f"\nWrote summaries/{out}.jsonl  ({meta['companies']} companies, {meta['total_tokens']} tokens)")


if __name__ == "__main__":
    main()
