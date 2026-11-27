# How to run everything

A step-by-step guide. Each step says what it does and roughly how long it takes.

## The idea in one picture

```mermaid
flowchart LR
    D[companies.jsonl] --> F[facts.py<br/>computes the numbers]
    F --> R[flags.py<br/>red flags + traffic light]
    R --> L[LLM<br/>only writes the text]
    L --> S[summaries/v2.jsonl]
    S --> C[checks.py<br/>automatic checks]
    C --> RES[results/RESULTS.md]
```

**Python finds the facts, the AI only writes.** The AI never does maths and never decides the traffic light.

| Version | What it is |
|---|---|
| `v0` | No AI. A template filled in by Python. "Do we even need an LLM?" baseline. |
| `v1` | Naive AI. Raw JSON in, summary out. The AI does everything. |
| `v2` | Facts + flags. Python computes everything; the AI writes it up. **The main system.** |
| `v3` | v2 + fixes: Python writes the rating line, each flag shows its source tab, a stricter number rule. **Change it after you see v2's results.** |

## The files

```
summariser/
  facts.py        turns a record into correct facts (all maths here)
  flags.py        red-flag rules + traffic light (thresholds at the top)
  versions.py     v0 template + the prompts for v1, v2, v3
  llm.py          calls the AI, caches every answer, waits for rate limits
  generate.py     writes summaries/<version>.jsonl
  checks.py       the automatic checks (numbers, flags, invented risks, rating, length)
  evaluate.py     scores every version -> results/RESULTS.md
  whatif.py       "what if" tests
  consistency.py  same question 3 times: same answer?
  show.py         print facts + flags for one company
tests/            unit tests (just test)
eval/labels.csv   YOUR traffic lights for 15 companies (you fill this in)
eval/user_test.csv  results of the small user test (you fill this in)
runs/responses/   every AI answer, saved (commit this folder!)
results/          scores and reports
```

---

## Step 1: Set up (10 min, does not count towards your 8 hours)

1. Create your repo: on the template page click **Use this template → Create a new repository** (make it **public**). Clone it.
2. Copy all the files from this folder into your repo (overwrite `Justfile`, `pyproject.toml`, `uv.lock` and `app/static/index.html`).
3. Install [Docker](https://www.docker.com/), [uv](https://docs.astral.sh/uv/) and [just](https://github.com/casey/just), then:

```bash
just setup        # installs Python 3.14 and the libraries
just test         # should say: 15 passed
```

> **Windows:** use WSL or Git Bash; `just` needs bash.

## Step 2: Get a free API key (5 min)

1. Groq: sign up at <https://console.groq.com>, open **API Keys**, create a key.
2. Copy `.env.example` to `.env` and paste it: `GROQ_API_KEY=gsk_...`
3. Optional, for the model comparison: a Gemini key from <https://aistudio.google.com/apikey> → `GEMINI_API_KEY=...`

`.env` is in `.gitignore`. **Never commit your key.**

Default models: Groq `openai/gpt-oss-120b`, Gemini `gemini-flash-latest`. Model names change often. If you get a "model not found" error, check the provider's model list and set e.g. `GROQ_MODEL=openai/gpt-oss-20b` in `.env`.

## Step 3: Look at the data the way the system does (15 min)

```bash
just show SYN-000545 SYN-000451 SYN-001389 SYN-000267
```

This prints the facts, red flags and traffic light Python computes. Read them and check they make sense to you. **You must be able to explain every rule in `flags.py` in the interview.**

## Step 4: Start the viewer

```bash
just up            # then open http://localhost:8000
```

`summaries/v0.jsonl` is already there. The company list shows a 🔴🟡🟢 badge from the version you pick.

## Step 5: Fill in YOUR labels (30 min). Do this BEFORE you look at the AI summaries.

Open `eval/labels.csv`. For each of the 15 companies, read the record in the viewer (not the summary!) and write `red`, `amber` or `green` in `my_rating`, plus a few words in `why`.

This is your **independent** check. The automatic checks use the same rules as the system, so they can't tell you whether the rules themselves are right. Your labels can.

## Step 6: Try the AI on 3 companies (2 min)

```bash
just try           # v2 on 3 companies -> summaries/try-v2.jsonl
```

Refresh the viewer and pick `try-v2`. If it looks fine, delete `summaries/try-v2.jsonl`.

## Step 7: Make the real versions

```bash
just summarise v1
just summarise v2
just summarise v3
```

- **Rate limits:** the script waits by itself when it gets close to the free limit, and retries if it's told to slow down. Just leave it running.
- **If it stops** (daily limit, internet, laptop sleep), run the same command again. Every answer is cached in `runs/responses/`, so nothing is lost and you never pay for the same call twice.
- **Daily limit:** Groq's free tier for this model is about **200,000 tokens/day**. Roughly: v1 ≈ 130k tokens, v2 ≈ 75k, v3 ≈ 70k for 50 companies. So plan it over 2 days:

| Day 1 (Saturday) | Day 2 (Sunday) |
|---|---|
| `just summarise v1`, `just summarise v2` (it may run into day 2, that's OK) | `just summarise v3`, `just whatif`, `just consistency` |

## Step 8: Score them (1 min, no AI)

```bash
just evaluate
```

Open `results/RESULTS.md`. It has:
- one table comparing all versions (numbers traceable, flags mentioned, invented risks, traffic light vs rules and vs **your labels**, tokens)
- **"What the checks caught"**: concrete examples per version. Use them for the "what my checks caught and how I fixed it" table in your case study.
- `results/per_company_<version>.csv` for the details.

## Step 9: Improve v2 → v3 (this is your experiment)

1. Read the "What the checks caught" section for **v2**.
2. Open 3–5 of those companies in the viewer and see what went wrong.
3. Change `SYSTEM_V3` in `summariser/versions.py` (or a rule in `flags.py`) to fix it.
4. Re-run `just summarise v3` and `just evaluate`. Write down what changed and what the numbers did.

Keep notes as you go (`notes.md`): what you saw, what you changed, what happened. That becomes your case study.

## Step 10: The extra tests

```bash
just whatif                 # 7 tests x 3 versions, ~21 calls
just consistency            # 8 companies x 3 runs x 2 versions, ~48 calls
just evaluate               # adds both tables to results/RESULTS.md
```

**Compare two models (optional):**

```bash
just summarise v2 --provider gemini --out v2-gemini
just evaluate
```

## Step 11: The small user test (1 hour, with 2–3 friends)

For each friend, pick 4–5 companies (mix red, amber and green). For each company:

1. Show only the **summary** (from your best version) in the viewer. Time how long until they decide: `go` (looks fine), `check` (look closer) or `stop` (avoid). Write it down.
2. Then show the **full record** (the tabs). Time it again and note their decision.
3. Fill in a row in `eval/user_test.csv`, for example:

```csv
participant,registrationNumber,version,seconds_summary,decision_summary,seconds_full_record,decision_full_record,comment
P1,SYN-000545,v3,20,stop,140,stop,"winding up was clear"
```

`just evaluate` adds a "User test" table. Be honest in the case study: they read the summary first, so the full-record decision is a bit biased by it.

## Step 12: Commit in small steps

Commit as you go, so your history tells the story, for example:
`Add facts and red-flag rules` → `Add v0 and v1` → `Add automatic checks` → `Add v2` → `v3: fix ...` → `Add case study`.

Commit `summaries/`, `results/` and `runs/responses/` too, so reviewers can re-run `just evaluate` without an API key.

## Common problems

| Problem | Fix |
|---|---|
| `Set GROQ_API_KEY in your .env file` | Step 2. The `.env` file must be in the project's top folder. |
| `model not found` / `model_decommissioned` | Set another model in `.env`, e.g. `GROQ_MODEL=openai/gpt-oss-20b` |
| It waits "rate limit: waiting 40s" a lot | Normal on the free tier. Leave it running. |
| 429 errors every time | You hit the **daily** limit. Continue tomorrow, or use `--provider gemini`. |
| Port 8000 busy | `APP_PORT=8001 just up` |
| A summary looks broken in the viewer | Look at the raw answer in `runs/responses/` (search for the registration number). |
