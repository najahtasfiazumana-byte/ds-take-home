"""The summary versions. Each one turns a company record into Markdown.

v0  No AI: a fixed template filled in by Python. The "do we even need an LLM?" baseline.
v1  Naive AI: the raw JSON record goes to the model with a simple prompt. The AI does everything.
v2  Facts + flags: Python computes facts, red flags and the rating; the AI only writes them up.
v3  v2 plus fixes: every flag explained in plain words (meanings written by me, not the AI), Python writes the
    rating line itself, every flag names its source tab, stricter number rule.
"""

import json

from summariser.facts import build_facts, facts_text, rm
from summariser.flags import RATING_EMOJI, RATING_LABEL, find_flags, flags_text, rating

AS_OF_NOTE = "The record is as of 31 December 2025."


def headline(r: str) -> str:
    return f"**{RATING_EMOJI[r]} {RATING_LABEL[r]}**"


# ---------------------------------------------------------------- v0: no AI


def v0(company: dict) -> str:
    f = build_facts(company)
    fl = find_flags(f)
    r = rating(fl)
    risks = [x for x in fl if x.severity != "note"]
    risks.sort(key=lambda x: x.severity != "high")
    notes = [x for x in fl if x.severity == "note"]
    out = [headline(r), "", "**Red flags**"]
    out += [f"- {x.text} *({x.source})*" for x in risks] or ["- None found"]
    fi = f["financials"]
    biz = f"{f['business']} · {f['state']} · since {f['incorporated'][:4]}"
    if fi:
        biz += f" · FY{fi['latest_year']} revenue {rm(fi['revenue'][fi['latest_year']])}"
    out += ["", f"**Business:** {biz}"]
    pe = f["people"]
    own = f"{pe['directors']} directors, {pe['shareholders']} shareholders"
    if pe["largest_shareholder"]:
        own += f"; largest holder {pe['largest_shareholder']['name']} ({pe['largest_shareholder']['percentage']:g}%)"
    out.append(f"**Ownership:** {own}")
    if notes:
        out.append("**Also note:** " + "; ".join(x.text for x in notes))
    return "\n".join(out)


# ---------------------------------------------------------------- v1: naive AI

SYSTEM_V1 = """You summarise company records for a team that vets companies before picking them as suppliers or project partners.
Write a short summary in Markdown that helps them decide whether the company is worth a closer look.
Start with one line giving an overall rating: 🔴 Red, 🟡 Amber or 🟢 Green."""


def v1_messages(company: dict) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM_V1},
        {"role": "user", "content": f"{AS_OF_NOTE}\n\n{json.dumps(company, separators=(',', ':'))}"},
    ]


# ---------------------------------------------------------------- v2: facts + flags, AI writes

SYSTEM_V2 = """You write the first thing a supplier-vetting analyst reads about a company. They have about 30 seconds.
They must decide: is this company worth a closer look, and what should they check first?

You get FACTS and RED FLAGS that code computed from the official record. They are correct. Your only job is to write them up clearly.

Rules:
1. Use only the facts given. Never calculate new numbers. Copy numbers exactly as written (e.g. "RM 13.0m", "21 months").
2. The first line must be exactly the RATING line you are given.
3. Mention every HIGH and MEDIUM flag, worst first. Do not add risks that are not in the list.
4. Being the plaintiff (the company suing others) is not a risk by itself. Never present it as one.
5. If information is missing or old (no accounts, missing years, old accounts), say so plainly.
6. Neutral, plain English. Do not tell the analyst what to decide.
7. At most 150 words.

Format (Markdown):
<the RATING line>

**Red flags**
- <one bullet per HIGH/MEDIUM flag, worst first, or "- None found">

**Business:** <one line: what it does, where, since when, latest revenue and its trend>
**Ownership:** <one line: who owns and runs it>
**Also note:** <one line with the NOTES, only if there are any>"""


def _payload(company: dict, explain: bool = False) -> tuple[str, str]:
    f = build_facts(company)
    fl = find_flags(f)
    r = rating(fl)
    return r, f"FACTS:\n{facts_text(f)}\n\nRED FLAGS AND NOTES:\n{flags_text(fl, explain=explain)}"


def v2_messages(company: dict) -> list[dict]:
    r, body = _payload(company)
    return [
        {"role": "system", "content": SYSTEM_V2},
        {"role": "user", "content": f"{AS_OF_NOTE}\n\nRATING line: {headline(r)}\n\n{body}"},
    ]


# ---------------------------------------------------------------- v3: v2 + fixes
# Why v3: (1) when I tried to rate companies myself, terms like "winding up" or "negative equity" did not tell me
# how serious they were, so each flag now says in plain words what it means (written by me in flags.MEANING, not by the AI);
# (2) Python writes the rating line, so the AI can never get it wrong; (3) each flag names the tab to check.

SYSTEM_V3 = """You write the first thing a supplier-vetting analyst reads about a company. They have about 30 seconds.
Many readers are not finance experts. They must decide: is this company worth a closer look, and what should they check first?

You get FACTS and RED FLAGS that code computed from the official record. They are correct. Your only job is to write them up clearly.
The rating line is added by code above your text, so do NOT write a rating yourself.

Rules:
1. Every number you write must appear in the FACTS or RED FLAGS exactly as written there (e.g. "RM 13.0m", "21 months", "0.60x").
   Never calculate, round or convert a number. If you are not sure, leave the number out.
2. One bullet per HIGH and MEDIUM flag, worst first: the fact, then " - " and its MEANING in plain words,
   then its source tab in italics, e.g. *(Litigation)*. Do not add risks that are not in the list.
3. Being the plaintiff (the company suing others) is not a risk by itself. Never present it as one.
4. If information is missing or old (no accounts, missing years, old accounts), say so plainly.
5. Plain, simple English. No jargon without its meaning. Do not tell the analyst what to decide.
6. At most 150 words.

Format (Markdown), exactly these parts:
**Red flags**
- <fact> - <what it means> *(<tab>)*   (or "- None found")

**Business:** <one line: what it does, where, since when, latest revenue and its trend>
**Ownership:** <one line: who owns and runs it>
**Also note:** <one line with the NOTES, only if there are any>"""


def v3_messages(company: dict) -> list[dict]:
    _, body = _payload(company, explain=True)
    return [
        {"role": "system", "content": SYSTEM_V3},
        {"role": "user", "content": f"{AS_OF_NOTE}\n\n{body}"},
    ]


def v3_finish(company: dict, text: str) -> str:
    r = rating(find_flags(build_facts(company)))
    return f"{headline(r)}\n\n{text.strip()}"


MESSAGES = {"v1": v1_messages, "v2": v2_messages, "v3": v3_messages}
FINISH = {"v3": v3_finish}
