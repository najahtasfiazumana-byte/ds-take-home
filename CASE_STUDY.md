# Case study: company summaries for supplier vetting

> **How to use this file:** it is an outline. Replace every `[TODO]` with your own results and words, and delete these grey notes.
> Keep it short: about 2–3 pages. Tables and screenshots beat long paragraphs.

**In short:** [TODO: 5 lines. The problem, your definition of a good summary, what you built, the headline result
(e.g. "v3: 100% of numbers traceable, 98% of red flags mentioned, matches my labels on 14/15"), and the biggest next step.]

Provider and models: [TODO: e.g. Groq `openai/gpt-oss-120b` (main), Gemini `gemini-flash-latest` (comparison)]. Companies used: all 50.

---

## 1. What a good summary is for this team, and why

The reader is an analyst vetting a company before it becomes a supplier or partner. They read the summary **first**, to
decide one thing: *is this company worth a closer look, and what should I check?* So a good summary:

1. **Puts the decision first.** A traffic light on the first line: 🔴 High risk / 🟡 Check first / 🟢 No major red flags.
2. **Lists the red flags, worst first.** The things that would make a vetting team stop: being wound up, winding-up
   petitions, negative equity, repeated losses, audit problems, cases *against* the company.
3. **Is 100% correct.** One wrong number in a credit report costs trust. Every number must come from the record.
4. **Never misses a serious red flag.** Missing a red flag is much worse than an extra line of text.
5. **Says what is missing or old.** No accounts, missing years, accounts 21 months old: absence of data is information.
6. **Is fast to read.** Under 150 words, same layout every time, so the analyst knows where to look.
7. **Is neutral.** It informs the decision; the analyst makes it.

Why these rules: [TODO: 2–3 sentences in your words. Link to what you saw in the data, e.g. below.]

What I found exploring the data, which shaped these rules:

| What I found | Company | Why it matters |
|---|---|---|
| Profitable and growing, but status "Winding up" + 8 cases against it | SYN-000545 | Financials alone would say "good supplier" |
| Negative equity makes the leverage ratio −106 | SYN-000451 | A naive reader sees "low leverage" |
| Many court cases, but all as **plaintiff** (chasing customers) | SYN-000267 | Counting cases would wrongly flag it |
| Fast-growing and profitable, but a **pending** winding-up petition | SYN-001389 | Growth hides a serious legal risk |
| No financial statements at all | SYN-000302, -000333, -001203 | Missing data must be said, not skipped |
| Latest accounts end March 2024 but the record is Dec 2025 | 8 companies | 21-month-old numbers need a warning |

## 2. What I built

**Python finds the facts, the AI only writes.**

```mermaid
flowchart LR
    D[Record] --> F[facts.py: all maths] --> R[flags.py: red flags + traffic light] --> L[LLM writes] --> S[Summary] --> C[Automatic checks]
```

- `facts.py` computes every number (revenue trend, current ratio, months since the last accounts, cases split by plaintiff/defendant).
- `flags.py` has about 25 plain red-flag rules with severities (high → 🔴, medium → 🟡, note → context only). The thresholds are at the top of the file.
- The LLM gets only the facts and flags and turns them into a short summary with a fixed layout.

I compared four versions:

| Version | What changes | Why |
|---|---|---|
| v0 | No AI: template | Baseline: do we need an LLM at all? |
| v1 | Raw JSON → LLM | Baseline: what does a naive approach get wrong? |
| v2 | Facts + flags → LLM | Main system |
| v3 | v2 + [TODO: what you changed after v2's results] | Fixes for what the checks caught in v2 |

Why an LLM at all, when v0 already passes the checks? [TODO: your view after comparing v0 and v3 in the viewer and in the
user test, e.g. readability, grouping related flags, explaining in plain words. Be honest if v0 is nearly as good: that is a
useful finding (cheaper, faster, no hallucination risk).]

## 3. How I know whether it's good

Five checks, from cheapest to strongest:

1. **Automatic checks** (no AI, run on every summary): every number traceable to the record; every high/medium red flag mentioned;
   no invented risks; traffic light present; under 150 words.
2. **My own labels:** I rated 15 companies myself from the full record, *before* reading any summary. This is the
   independent check: the automatic checks share the system's rules, so they can't tell me whether the rules are right.
3. **"What if" tests:** take a clean company, change one thing (negative equity, a pending winding-up petition, ...), and check
   the summary reacts. Includes a control: the company suing a customer should stay green.
4. **Consistency:** the same 8 companies, 3 runs each, at temperature 0.7.
5. **A small user test:** [TODO: n] people, [TODO: n] decisions, summary vs full record.

### Results

[TODO: paste the main table from `results/RESULTS.md`, keep the most important rows]

| Check | v0 | v1 | v2 | v3 |
|---|---|---|---|---|
| Numbers traceable to the record | | | | |
| Red flags mentioned (recall) | | | | |
| HIGH red flags mentioned | | | | |
| Summaries with an invented risk | | | | |
| Traffic light matches my labels | | | | |
| "What if" tests passed | | | | |
| Tokens per company | | | | |

### What my checks caught, and how I fixed it

| What the check found | Example | What I changed | Result |
|---|---|---|---|
| [TODO] | [TODO: SYN-...] | [TODO] | [TODO: before → after] |
| | | | |
| | | | |

[TODO: one screenshot from the viewer: v1 vs v3 side by side on SYN-000545 or SYN-000451.]

Where my labels disagreed with the rules: [TODO: which companies and why. Did you change a rule, or keep it?]

Limits of this evaluation: the automatic checks use regular expressions (a flag phrased in an unusual way can be missed), my
labels are one person's judgement, and the user test is small and not blind.

## 4. What I'd do next, and how I'd keep improving it

1. **Tune the red-flag rules with the real vetting team.** Show them 50 summaries, collect "agree/disagree + why", and adjust the thresholds.
2. **Track it in use:** log which summaries analysts open the full record for, and which flags they mark as wrong. Re-run `just evaluate` on every prompt or model change, like unit tests.
3. **Industry comparison:** "net margin is in the bottom 20% of F&B companies" means more than a raw number.
4. **Update when the company changes:** a new court case or a new filing should refresh the summary and its traffic light.
5. **A bigger, blind user test** with real analysts, and more labelled companies.
6. [TODO: anything you didn't have time for]

## How I used AI tools

[TODO: be specific and honest, e.g. "I used Claude to help plan the approach and write a first version of the code. I read,
ran and changed all of it, and decided the red-flag rules and thresholds myself after reading the records. The prompts
were tuned by me based on the evaluation results."]

Time spent: [TODO: about N hours. Rough split.]
