# charity-deep-dive-chicago

## why

i want my donations to go where the next dollar does the most good, and i want the receipts.

this compares chicago charities working on **mental health**, **homelessness**, **substance use**, and **sexual exploitation** using effective-altruism metrics, CEO pay, reserves, and a tiered "impact per dollar", with a few global benchmark charities for scale.

## how to use

open your favorite agent and say "read generate-charity-deep-dive.md and update relevant files"

## i want to see it

live: [meltingscales.github.io/charity-deep-dive-chicago/charities.html](https://meltingscales.github.io/charity-deep-dive-chicago/charities.html)

source: [./charities.html](./charities.html)

### tools

`tools/charities.py` (python 3, stdlib only) handles the ledger embedded in `charities.html`: `status`, `start-run`, `import`, `extract`, `embed`, `derive`, `check`, `stats`. `tools/research-brief.md` is the brief for research agents. `python3 tools/charities.py check` must print `OK` before committing.

## scheduled task

runs monthly. only for me :) no snooping

## disclaimer

not financial, tax or legal advice. numbers come from public IRS filings and evaluator reports, which lag 1–2 years. verify with the charity before giving.
