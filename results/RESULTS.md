# Results

Made by `just evaluate`. Every check is automatic and uses no AI (see `summariser/checks.py`).

| Check | v0 | v1 | v2 |
|---|---|---|---|
| Model | none (template) | openai/gpt-oss-120b | openai/gpt-oss-120b |
| Companies | 50 | 50 | 50 |
| Average words | 55 | 389 | 70 |
| Over 150 words | 0 / 50 | 49 / 50 | 0 / 50 |
| Numbers traceable to the record | 100% (335/335) | 94% (1899/2027) | 100% (425/425) |
| Summaries with an untraceable number | 0 / 50 | 44 / 50 | 0 / 50 |
| Red flags mentioned (recall) | 100% (90/90) | 86% (77/90) | 100% (90/90) |
| HIGH red flags mentioned | 100% (16/16) | 100% (16/16) | 100% (16/16) |
| Summaries with an invented risk | 0 / 50 | 0 / 50 | 0 / 50 |
| Traffic light given | 50 / 50 | 50 / 50 | 50 / 50 |
| Traffic light matches the rules | 100% | 66% | 100% |
| Red companies NOT rated red | 0 / 13 | 7 / 13 | 0 / 13 |
| Traffic light matches my labels | no labels yet | no labels yet | no labels yet |
| Tokens used | – | 130453 | 49349 |
| Tokens per company | – | 2609 | 987 |

## What the checks caught

### v0

- nothing caught

### v1

- SYN-000029: rated amber, rules say green
- SYN-000148: untraceable number(s) '24', '1.0', '35', '55'
- SYN-000165: untraceable number(s) '24', '97 %', '62 %'
- SYN-000165: missed flag(s) stale_accounts
- SYN-000217: untraceable number(s) '24', '24,', 'RM 80', '2.5×'
- SYN-000267: untraceable number(s) '24', '24', '0.5', '0.85'
- ... and 67 more (see per_company_v1.csv)

Most often missed flags: stale_accounts (8), missing_years (4), audit_2022 (1)

### v2

- nothing caught
