"""Red-flag rules and the traffic-light rating.

Each rule is plain Python, so the reasons for a rating are always visible and testable.
The thresholds are my judgement for a supplier-vetting team; they should be tuned with the team's feedback.

Severity:
  high   -> any one of these makes the rating red ("stop or dig deep")
  medium -> any of these makes the rating amber ("check these points first")
  note   -> useful context, does not change the rating
"""

from dataclasses import dataclass

from summariser.facts import pct, rm

# Thresholds (change them here, then re-run).
HIGH_LIABILITIES_TO_EQUITY = 2.0
LOW_CURRENT_RATIO = 1.0
WEAK_INTEREST_COVER = 1.5
BIG_REVENUE_DROP = -0.20
STALE_ACCOUNTS_MONTHS = 18
RECENT_MONTHS = 12
YOUNG_COMPANY_YEARS = 3


@dataclass(frozen=True)
class Flag:
    code: str
    severity: str  # "high" | "medium" | "note"
    text: str
    source: str  # which tab of the record it comes from
    pattern: str  # regex: does a summary mention this flag? (used by the evaluation)


RATING_EMOJI = {"red": "🔴", "amber": "🟡", "green": "🟢"}
RATING_LABEL = {"red": "High risk", "amber": "Check first", "green": "No major red flags"}

P_LOSS = r"\bloss"
P_WUP = r"winding[- ]?up (petition|order)|petition(s)? to wind"
P_AUDIT = r"disclaim|going[- ]concern|(?<!un)qualified|adverse opinion|audit"


def find_flags(f: dict) -> list[Flag]:
    flags: list[Flag] = []
    add = flags.append

    # ---------- Profile ----------
    if f["status"] != "Active":
        add(
            Flag(
                "status_not_active",
                "high",
                f"Company status is '{f['status']}'",
                "Overview",
                r"wind(ing)?[- ]?up|wound up|liquidat|not active|status",
            )
        )

    for n in f["former_names"]:
        if n["months_ago"] < RECENT_MONTHS:
            add(
                Flag(
                    "recent_name_change",
                    "medium",
                    f"Changed its name {n['months_ago']} month{'s' if n['months_ago'] != 1 else ''} before the record date (was {n['name']})",
                    "Overview",
                    r"renam|name change|changed (its )?name|formerly|former name|previously (known|called)",
                )
            )
        else:
            add(
                Flag(
                    "older_name_change",
                    "note",
                    f"Formerly {n['name']} (changed {n['changed_on']})",
                    "Overview",
                    r"renam|name change|changed (its )?name|formerly|former name|previously",
                )
            )

    if f["age_years"] < YOUNG_COMPANY_YEARS:
        add(
            Flag(
                "young_company",
                "note",
                f"Young company: incorporated {f['incorporated']}",
                "Overview",
                r"young|new(ly)? (company|incorporated|formed|business)|start-?up|incorporated (in )?20(2[3-5])|founded",
            )
        )

    # ---------- People ----------
    pe = f["people"]
    for s in pe["corporate_shareholders"]:
        add(
            Flag(
                "corporate_parent",
                "note",
                f"{s['percentage']:g}% owned by {s['name']}",
                "Directors & Shareholders",
                r"parent|subsidiar|owned by|holdings|group",
            )
        )
    if pe["directors_appointed_last_12_months"] >= 2:
        add(
            Flag(
                "board_changes",
                "note",
                f"{pe['directors_appointed_last_12_months']} of {pe['directors']} directors appointed in the last 12 months",
                "Directors & Shareholders",
                r"director|board",
            )
        )

    # ---------- Financials ----------
    fi = f["financials"]
    if fi is None:
        add(
            Flag(
                "no_financials",
                "high",
                "No financial statements on record",
                "Financials",
                r"no financial|not filed|no (accounts|statements)|financ\w+ (data |information |statements )?(is |are )?"
                r"(not |un)available|without (any )?financ|missing financ",
            )
        )
    else:
        latest = fi["latest_year"]
        losses = fi["loss_years"]
        if latest in losses and len(losses) >= 2:
            add(
                Flag(
                    "repeated_losses",
                    "high",
                    f"Losses in {len(losses)} of {len(fi['years'])} years, including FY{latest} "
                    f"({rm(fi['profit_after_tax'][latest])})",
                    "Financials",
                    P_LOSS,
                )
            )
        elif latest in losses:
            add(
                Flag(
                    "latest_loss", "medium", f"Loss in FY{latest} ({rm(fi['profit_after_tax'][latest])})", "Financials", P_LOSS
                )
            )
        elif losses:
            add(
                Flag(
                    "past_losses",
                    "medium",
                    f"Back in profit in FY{latest}, after losses in {', '.join(f'FY{y}' for y in losses)}",
                    "Financials",
                    P_LOSS,
                )
            )

        if fi["negative_equity"]:
            add(
                Flag(
                    "negative_equity",
                    "high",
                    f"Negative equity ({rm(fi['total_equity_latest'])}): liabilities exceed assets",
                    "Financials",
                    r"negative (equity|net (worth|assets))|liabilities exceed|insolven|deficit|equity (of|is|was|at) -",
                )
            )
        elif fi["debt_to_equity_latest"] is not None and fi["debt_to_equity_latest"] > HIGH_LIABILITIES_TO_EQUITY:
            add(
                Flag(
                    "high_leverage",
                    "medium",
                    f"High liabilities: {fi['debt_to_equity_latest']:.2f}x equity",
                    "Financials",
                    r"leverage|geared|gearing|liabilit|debt",
                )
            )

        for o in fi["non_clean_opinions"]:
            sev = "high" if o["year"] == latest else "medium"
            add(Flag(f"audit_{o['year']}", sev, f"Auditor's opinion in FY{o['year']}: {o['opinion']}", "Financials", P_AUDIT))

        if fi["operating_cash_flow_latest"] < 0:
            add(
                Flag(
                    "negative_cash_flow",
                    "medium",
                    f"Negative operating cash flow in FY{latest} ({rm(fi['operating_cash_flow_latest'])})",
                    "Financials",
                    r"cash",
                )
            )

        cr = fi["current_ratio_latest"]
        if cr is not None and cr < LOW_CURRENT_RATIO:
            add(
                Flag(
                    "low_liquidity",
                    "medium",
                    f"Current ratio {cr:.2f}: short-term debts exceed short-term assets",
                    "Financials",
                    r"current ratio|liquidity|short[- ]term|current (assets|liabilities)",
                )
            )

        icr = fi["interest_coverage_latest"]
        if icr is not None and 0 <= icr < WEAK_INTEREST_COVER:
            add(Flag("weak_interest_cover", "medium", f"Weak interest cover: {icr:.2f}x", "Financials", r"interest"))

        ch = fi["revenue_change_first_to_latest"]
        if ch is not None and ch <= BIG_REVENUE_DROP:
            add(
                Flag(
                    "revenue_decline",
                    "medium",
                    f"Revenue down {pct(-ch)} from FY{fi['years'][0]} to FY{latest}",
                    "Financials",
                    r"(revenue|sales|turnover)\W+(?:\w+\W+){0,8}?(fell|fall|down|declin|drop|decreas|shr[ai]nk|lower)"
                    r"|(fall|fell|declin|drop|decreas)\w*\W+(?:\w+\W+){0,4}?(revenue|sales|turnover)",
                )
            )

        if fi["months_since_latest_year_end"] > STALE_ACCOUNTS_MONTHS:
            add(
                Flag(
                    "stale_accounts",
                    "medium",
                    f"Latest accounts are {fi['months_since_latest_year_end']} months old (FY ended {fi['latest_year_end']})",
                    "Financials",
                    r"\b(old|stale|outdated|out[- ]of[- ]date|dated)\b|\d+ months",
                )
            )

        if fi["missing_years"]:
            add(
                Flag(
                    "missing_years",
                    "medium",
                    f"No accounts for {', '.join(f'FY{y}' for y in fi['missing_years'])}",
                    "Financials",
                    r"missing|gap|no (accounts|financials|statements|data) for|not (available|filed) for|FY20\d\d (is )?absent",
                )
            )

    # ---------- Litigation ----------
    d = f["litigation"]["as_defendant"]
    for status, code, label in (
        ("Pending", "winding_up_petition_pending", "Pending winding-up petition"),
        ("Judgment entered", "winding_up_judgment", "Judgment entered on winding-up petition"),
    ):
        ws = [w for w in d["winding_up_petitions"] if w["status"] == status]
        if ws:
            add(
                Flag(
                    code,
                    "high",
                    f"{label}{'s' if len(ws) > 1 else ''} against the company ("
                    + "; ".join(f"filed {w['filed_on']}, {rm(w['claim'])}" for w in ws)
                    + ")",
                    "Litigation",
                    P_WUP,
                )
            )
    past = [w for w in d["winding_up_petitions"] if w["status"] not in ("Pending", "Judgment entered")]
    if past:
        add(
            Flag(
                "past_winding_up_petitions",
                "medium",
                f"{len(past)} earlier winding-up petition(s) against the company, since "
                + ", ".join(w["status"].lower() for w in past),
                "Litigation",
                P_WUP,
            )
        )
    if d["pending"]:
        add(
            Flag(
                "pending_cases_against",
                "medium",
                f"{d['pending']} pending case(s) against the company, {rm(d['pending_claims'])} claimed",
                "Litigation",
                r"pending|ongoing|open (case|claim)|unresolved|outstanding",
            )
        )
    if d["judgments_against"]:
        add(
            Flag(
                "judgments_against",
                "medium",
                f"{d['judgments_against']} court judgment(s) entered against the company, {rm(d['judgment_claims'])} claimed",
                "Litigation",
                r"judg(e)?ment",
            )
        )

    p = f["litigation"]["as_plaintiff"]
    if p["total"]:
        add(
            Flag(
                "plaintiff_cases",
                "note",
                f"Company is the plaintiff in {p['total']} case(s) (it is suing others, e.g. to recover debts). "
                "Not a risk by itself.",
                "Litigation",
                r"plaintiff|suing|sued (customers|others)|recover|brought by",
            )
        )
    return flags


def rating(flags: list[Flag]) -> str:
    if any(fl.severity == "high" for fl in flags):
        return "red"
    if any(fl.severity == "medium" for fl in flags):
        return "amber"
    return "green"


# Plain-English meaning of each flag, written once by a person (not the AI), so the explanation is always the same
# and always correct. Added in v3 after I found that terms like "winding up" don't tell a non-expert how serious they are.
MEANING = {
    "status_not_active": "the company is being closed down, so it may not be able to deliver or finish a contract",
    "winding_up_petition_pending": "a creditor has asked the court to close the company because it was not paid",
    "winding_up_judgment": "a court has ruled on a request to close the company over unpaid debts",
    "past_winding_up_petitions": "creditors have tried to close the company before, a sign of payment problems",
    "negative_equity": "the company owes more than everything it owns",
    "no_financials": "there are no accounts, so its finances cannot be checked at all",
    "repeated_losses": "it keeps losing money, which uses up its reserves",
    "latest_loss": "it lost money in its most recent year",
    "past_losses": "it lost money recently, so check that the recovery is lasting",
    "high_leverage": "it relies heavily on debt, which makes it fragile if business slows",
    "negative_cash_flow": "more cash went out of the business than came in",
    "low_liquidity": "it may struggle to pay bills due within a year",
    "weak_interest_cover": "its profit barely covers the interest on its loans",
    "revenue_decline": "its sales are shrinking",
    "stale_accounts": "the newest accounts are old, so the numbers may no longer be true",
    "missing_years": "a year of accounts is missing, so the picture is incomplete",
    "recent_name_change": "a recent new name can hide a company's history, so check the old name too",
    "pending_cases_against": "others are suing the company and the cases are still open",
    "judgments_against": "courts have already ruled against the company",
}


def meaning(code: str) -> str:
    if code.startswith("audit_"):
        return "the auditor had doubts about the accounts, so the numbers are less reliable"
    return MEANING.get(code, "")


def flags_text(flags: list[Flag], explain: bool = False) -> str:
    order = {"high": 0, "medium": 1, "note": 2}
    lines = []
    for fl in sorted(flags, key=lambda x: order[x.severity]):
        why = f" MEANING: {meaning(fl.code)}." if explain and fl.severity != "note" and meaning(fl.code) else ""
        lines.append(f"- [{fl.severity.upper()}] {fl.text} (source: {fl.source}).{why}")
    return "\n".join(lines) if lines else "- none"
