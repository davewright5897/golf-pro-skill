# Getting and reading GHIN data

## Three ways in, easiest first

Cannot run scripts? Take screenshots or pasted text and use `no-shell.md`, section 4.

**1. Screenshots or pasted text.** The golfer opens their score history in the GHIN app or on ghin.com and sends screenshots or copies the list. From screenshots, read the rows into a CSV yourself, show the golfer how many rows you read and flag any you could not make out. Pasted text can go straight in:

```bash
python3 scripts/ghin_stats.py - < pasted.txt
```

The parser needs one round per line. If a paste splits a round across lines, turn it into a CSV first.

**2. A CSV the golfer keeps.** `python3 scripts/ghin_stats.py --template > scores.csv` gives the columns. Only date and score are required. Add rating, slope and differential when known. `assets/sample_ghin_scores.csv` shows the hole-by-hole layout with made-up data.

**3. Automatic pull.** Only when the golfer asks for it and has set their own sign-in as environment variables:

```bash
# GHIN_NUMBER, GHIN_PASSWORD and GHIN_WEB_API_KEY are already set in the environment
python3 scripts/ghin_stats.py --fetch --save PROFILE_FOLDER/ghin.json
```

`GHIN_WEB_API_KEY` is the public ghin.com web-app key, published in the MIT-licensed [n8io/ghin](https://github.com/n8io/ghin) source. It is not a personal secret, but it is left out of this skill so secret scanners do not flag it. It is not needed with a `GHIN_TOKEN`.

This needs internet access. Many chat apps run code with no outside connection, so there use way 1 or 2.

Tell them first: this uses the private service behind ghin.com, not an official one. It may break without warning and may not be allowed under GHIN's terms. It only reads scores. Never ask for the password in chat, print it, or put it in a file. If sign-in fails, do not keep retrying; use way 1.

## Reading the report

| Line | Meaning |
|---|---|
| Index | Best 8 of the last 20 differentials. "Estimated" leaves out caps and exceptional-score cuts; pass `--index` with the official number |
| Differential | The score corrected for course difficulty. Compare these across courses, not raw scores |
| Typical minus good | How far normal days are from the days that make the index. A big gap means consistency is the job |
| No clear change | The difference is within normal round-to-round noise |
| Leak estimates | Rough ranking against typical golfers of that handicap. Not strokes gained |

`--target 10` compares with a 10 handicap, to show what has to change to get there.

Peer figures are Shot Scope averages as tabulated by [DataTee](https://www.datatee.golf/golf-stats/by-handicap/). Outside 0 to 25 they use the nearest end. "Par saved" from GHIN is close to, but not the same as, their "up and down".

## Limits

- Scores in GHIN are adjusted: no hole counts more than net double bogey.
- Hole stats exist only for rounds posted hole by hole with stats filled in. Blank is not zero.
- GHIN data did not show penalty strokes or shot distances in the formats checked. Ask the golfer to note penalties.
- Nine-hole differentials are used as given. The script does not work them out itself.

## Asking for better data

"For your next five rounds, post hole by hole and fill in putts, fairways and greens. Jot penalties on the card." That is enough to unlock the leak table.
