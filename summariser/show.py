"""Print the facts, red flags and rating for one company: uv run python -m summariser.show SYN-000545"""

import sys

from summariser.data import by_id, load_companies
from summariser.facts import build_facts, facts_text
from summariser.flags import find_flags, flags_text, rating


def main() -> None:
    companies = by_id(load_companies())
    for reg in sys.argv[1:] or ["SYN-000545"]:
        f = build_facts(companies[reg])
        fl = find_flags(f)
        print(f"{facts_text(f)}\n\nRED FLAGS AND NOTES:\n{flags_text(fl)}\n\nRATING: {rating(fl).upper()}\n{'-' * 60}")


if __name__ == "__main__":
    main()
