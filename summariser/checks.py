"""Automatic checks for one summary. No AI involved, so they are cheap, fast and repeatable.

1. numbers   - is every number in the summary traceable to the record (or to the facts computed from it)?
2. flags     - is every HIGH/MEDIUM red flag mentioned? (recall)
3. invented  - does the summary claim a risk that is not in the record?
4. rating    - does the traffic light match the rules / your own labels?
5. format    - length and structure.
"""

import re

from summariser.facts import build_facts, facts_text
from summariser.flags import find_flags, flags_text, rating

MAX_WORDS = 150

# Some models write look-alike characters: non-breaking hyphens (2024‑03‑31), narrow spaces (97 %), curly quotes.
# They look the same to a reader but break simple text matching, so turn them into plain ASCII before checking.
_LOOKALIKES = str.maketrans(
    {
        "‐": "-",
        "‑": "-",
        "‒": "-",
        "–": "-",
        "—": "-",
        "−": "-",
        " ": " ",
        " ": " ",
        " ": " ",
        " ": " ",
        "\u200b": "",
        "‘": "'",
        "’": "'",
        "“": '"',
        "”": '"',
    }
)


def normalise(text: str) -> str:
    return text.translate(_LOOKALIKES)


# ---------------------------------------------------------------- 1. numbers

_STRIP = [
    r"SYN-\d+",
    r"CASE-[\w-]+",
    r"\d{4}-\d{2}(-\d{2})?",  # 2024-03-31, 2024-03
    r"\b\d{1,2}/\d{1,2}/\d{2,4}\b",  # 31/03/2024
    r"\b\d{1,2}(st|nd|rd|th)?\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b",  # 31 March 2024
    r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2}(st|nd|rd|th)?\b",  # March 31, 2024
    r"\bFY\s?\d{4}\b",
    r"\bFY\d{2}\b",
    r"(Director|Shareholder|Audit Firm|Firm)\s+\d+",
    r"\b(19[5-9]\d|20[0-3]\d)\b",  # names and years are not "numbers"
]
_NUM = re.compile(
    r"(?P<rm>RM\s*)?(?P<n>\d[\d,]*(?:\.\d+)?)\s*(?P<unit>%|x\b|×|bn\b|billion\b|m\b|mn\b|mil\b|million\b|k\b|thousand\b)?",
    re.I,
)
_SCALE = {"bn": 1e9, "billion": 1e9, "m": 1e6, "mn": 1e6, "mil": 1e6, "million": 1e6, "k": 1e3, "thousand": 1e3}


def extract_numbers(text: str) -> list[tuple[str, float, float]]:
    """(as written, value, tolerance) for each number in the text."""
    t = normalise(text)
    for p in _STRIP:
        t = re.sub(p, " ", t, flags=re.I)
    out = []
    for m in _NUM.finditer(t):
        raw = m.group("n").replace(",", "")
        if not raw.strip("0.") and raw:  # "0" alone is fine to skip
            continue
        val = float(raw)
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        unit = (m.group("unit") or "").lower()
        scale = _SCALE.get(unit, 1.0)
        half = 0.5 * 10 ** (-decimals) * scale
        tol = max(half, abs(val * scale) * 0.006) + 1e-9
        out.append((m.group(0).strip(), val * scale, tol))
    return out


def _all_numbers(obj, acc: list[float]) -> None:
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        acc.append(abs(float(obj)))
        if isinstance(obj, float) and abs(obj) < 100:
            acc.append(abs(obj * 100))  # ratios shown as percentages
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(k, (int, float)):
                acc.append(float(k))
            _all_numbers(v, acc)
    elif isinstance(obj, list):
        acc.append(float(len(obj)))
        for v in obj:
            _all_numbers(v, acc)


def allowed_numbers(company: dict) -> list[float]:
    acc: list[float] = []
    f = build_facts(company)
    _all_numbers(company, acc)
    _all_numbers(f, acc)
    fl = find_flags(f)
    for txt in (facts_text(f), flags_text(fl)):
        acc += [abs(v) for _, v, _ in extract_numbers(txt)]
    return sorted(set(acc))


def unverified_numbers(summary: str, company: dict) -> tuple[int, list[str]]:
    allowed = allowed_numbers(company)
    found = extract_numbers(summary)
    bad = [s for s, v, tol in found if not any(abs(abs(v) - a) <= tol for a in allowed)]
    return len(found), bad


# ---------------------------------------------------------------- 3. invented risks


def _says(pattern: str, text: str) -> bool:
    """True if the text says this, ignoring simple negations like 'no losses' or 'without any'."""
    for m in re.finditer(pattern, text, re.I):
        before = text[max(0, m.start() - 25) : m.start()].lower()
        if not re.search(r"\b(no|not|none|without|nor|never|zero)\b[^.;\n]*$", before):
            return True
    return False


def invented_risks(summary: str, company: dict) -> list[str]:
    f = build_facts(company)
    codes = {x.code for x in find_flags(f)}
    fi, li = f["financials"], f["litigation"]
    out = []
    if (
        _says(r"negative (equity|net (worth|assets))|liabilities exceed (its )?(total )?assets|insolven", summary)
        and "negative_equity" not in codes
    ):
        out.append("claims negative equity / insolvency")
    if (
        _says(r"winding[- ]?up|wound up|liquidat", summary)
        and not li["as_defendant"]["winding_up_petitions"]
        and f["status"] == "Active"
    ):
        out.append("claims winding-up / liquidation")
    # Only a claim that the company actually made a loss counts: not "loss of key customers" or "could push it into loss".
    claims_loss = (
        r"\b(net|operating|pre-tax|after-tax|annual|a)\s+loss(es)?\b(?!\s+of\b)"
        r"|\b(made|recorded|reported|posted|incurred|ran|swung to|fell into)\s+(a\s+)?(net\s+)?loss(es)?\b"
        r"|\bloss-making\b|\bunprofitable\b|\blosses\s+in\s+FY"
    )
    if _says(claims_loss, summary) and fi and not fi["loss_years"]:
        out.append("claims losses")
    if (
        _says(r"disclaim|going[- ]concern|(?<!un)qualified opinion|adverse opinion", summary)
        and fi
        and not fi["non_clean_opinions"]
    ):
        out.append("claims an audit problem")
    if _says(r"no financial (statements|records|data|information)|accounts (were |are )?not filed", summary) and fi:
        out.append("claims no financials")
    if (
        fi
        and (fi["negative_equity"] or (fi["debt_to_equity_latest"] or 0) > 2)
        and re.search(r"\b(low|modest|healthy|conservative|manageable)\s+(leverage|debt|gearing|liabilities)", summary, re.I)
    ):
        out.append("calls debt low although liabilities are high or equity is negative")
    if li["as_defendant"]["total"] == 0 and _says(
        r"defendant|sued by|being sued|cases against (the company|it)|claims against (the company|it)", summary
    ):
        out.append("treats the company as being sued (it is only the plaintiff, or has no cases)")
    return out


# ---------------------------------------------------------------- 4. rating


def parse_rating(summary: str) -> str | None:
    """The traffic light from the first line of the summary (emoji or word)."""
    lines = [ln for ln in normalise(summary).strip().splitlines() if ln.strip()]
    head = lines[0].lower() if lines else ""
    rules = (
        ("red", "🔴", r"\bred\b(?! flag)|high risk"),
        ("amber", "🟡🟠", r"\bamber\b|\byellow\b|check first|medium risk"),
        ("green", "🟢", r"\bgreen\b|no major|low risk"),
    )
    for r, emoji, _ in rules:
        if any(e in head for e in emoji):
            return r
    for r, _, words in rules:
        if re.search(words, head):
            return r
    return None


# ---------------------------------------------------------------- all together


def word_count(summary: str) -> int:
    return len(re.findall(r"[A-Za-z0-9][\w'.,%-]*", summary))


def check(summary: str, company: dict) -> dict:
    summary = normalise(summary)
    f = build_facts(company)
    fl = find_flags(f)
    risks = [x for x in fl if x.severity in ("high", "medium")]
    high = [x for x in risks if x.severity == "high"]
    missed = [x.code for x in risks if not re.search(x.pattern, summary, re.I)]
    n_nums, bad_nums = unverified_numbers(summary, company)
    plaintiff_note = next((x for x in fl if x.code == "plaintiff_cases"), None)
    return {
        "registrationNumber": company["registrationNumber"],
        "words": word_count(summary),
        "too_long": word_count(summary) > MAX_WORDS,
        "numbers": n_nums,
        "unverified_numbers": bad_nums,
        "flags": len(risks),
        "flags_missed": missed,
        "high_flags": len(high),
        "high_missed": [x.code for x in high if x.code in missed],
        "invented": invented_risks(summary, company),
        "rating": parse_rating(summary),
        "rules_rating": rating(fl),
        "plaintiff_only": bool(plaintiff_note) and f["litigation"]["as_defendant"]["total"] == 0,
    }
