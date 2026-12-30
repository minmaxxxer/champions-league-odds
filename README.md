# Champions League and Europa League odds in football-data.co.uk columns

football-data.co.uk has no European cups. These four CSV files add **560 Champions League and 540 Europa League matches** in the same columns, so a model built on its league files reads them without renaming `HomeTeam`, `FTR` or `B365CH`. Both cups include qualifying, the league phase and the knockout rounds, with opening and closing odds, match statistics and goals at 90 minutes.

The [notebook](notebook.ipynb) asks what bookmakers charge at each stage: at the close, the same eight firms take 7.08% in qualifying and 5.66% in the league phase.

| File in `data/` | Season | Matches |
|---|---|---:|
| `UCL_2024_25.csv` | Champions League 2024/25 | 279 |
| `UCL_2025_26.csv` | Champions League 2025/26 | 281 |
| `UEL_2024_25.csv` | Europa League 2024/25 | 269 |
| `UEL_2025_26.csv` | Europa League 2025/26 | 271 |

## Combine cups with your own league files

Run these ten lines from this folder with your own English and Spanish league files for the same season. They keep the shared columns and sort the combined schedule by British kickoff time. The team labels include `Man United`, `Ath Madrid`, `Ein Frankfurt` and `Sp Lisbon`.

```python
import pandas as pd
ucl = pd.read_csv("data/UCL_2025_26.csv")
england = pd.read_csv("E0.csv")
spain = pd.read_csv("SP1.csv")
frames = [england, spain, ucl]
games = pd.concat(frames, join="inner", ignore_index=True)
stamp = games["Date"] + " " + games["Time"]
games["kickoff"] = pd.to_datetime(stamp, format="%d/%m/%Y %H:%M")
games = games.sort_values("kickoff", ignore_index=True)
print(games[["Div", "kickoff", "HomeTeam", "AwayTeam", "FTR"]].tail())
```

`team_names.csv` records the domestic spelling, country code, export ID and public naming reference for all 71 clubs from the eleven covered countries. The references are independent project dictionaries. An ID conflict prevents a rename. Other clubs retain their short names with the country suffix removed, so `KuPS (Fin)` becomes `KuPS`. Review new names when adding older seasons.

## Coverage across both seasons

Counts refer to the 1,100 matches of both cups and say how many have all fields of the group. Empty cells mean unavailable. A real goalless draw or level handicap can contain zero.

| Fields | Matches | Closing where applicable |
|---|---:|---:|
| Teams, date, time, full and half-time results | 1,100 | |
| Shots, shots on target, fouls, corners, reds | 1,052 | |
| Yellow cards | 1,022 | |
| Referee | 0 | |
| Score after extra time / shoot-out score | 48 / 23 | |
| bet365 home, draw, away | 1,100 | 1,100 |
| Pinnacle home, draw, away | 972 | 794 |
| Betfair Exchange home, draw, away | 32 | 1,089 |
| bet365 over and under 2.5 goals | 1,100 | 1,100 |
| Pinnacle over and under 2.5 goals | 966 | 776 |
| Main Asian handicap line | 1,100 | 1,100 |
| bet365 prices on that handicap | 414 | 1,099 |
| Pinnacle prices on that handicap | 301 | 796 |

The first 120 fields follow the 2024/25 football-data results header. Additional bookmaker columns include Betfred, BetMGM, BetVictor, Coral, Ladbrokes and Interwetten. `Stage`, `Round`, `ExtraTimeHG/AG`, `PenaltiesHG/AG`, `Season` and `MatchID` follow. Use `--fixtures` for the newer 113-column prefix. Both layouts contain the same fields.

`FTHG`, `FTAG` and `FTR` stop at regulation time including stoppages. Extra-time scores are cumulative. Shoot-out scores count kicks separately. Whole-match statistics can include extra time, so those cells stay empty in extended matches. Red cards use the statistics sheet first, then the match summary. Read `Round` together with `Stage` because a qualifying round can also be called Final.

**Prices without C are opening quotes.** They can precede the Tuesday or Friday snapshots in domestic files. C means the last pre-match quote on a finished game. Explicitly inactive last quotes and incomplete markets are excluded. That leaves out 178 closing prices of Pinnacle, 176 of them from July to October 2025, when most of its prices were withdrawn before kickoff. `PS` becomes `P` for totals and handicaps. `BF` is the sportsbook and `BFE` the exchange. `Max` and `Avg` use one complete listing per fixed-odds brand, preferring the unsuffixed name then alphabetical licence order. Averages round to two decimals. Exchanges are excluded.

The main home handicap changed in 686 matches. The supplied export contains prices only on the final line. We retain `AHh` from the opening consensus and leave unmatched prices empty. Request all handicap lines to improve coverage.

## Convert another season

Both cups go back to 2005/06. Use this input in the [football odds tool](https://minmaxxxer.dev/gh-ucl-tool), export JSON or JSON Lines and keep `team_names.csv` beside the script.

```json
{
  "mode": "seasons",
  "leagues": ["Europe: Champions League", "Europe: Europa League"],
  "seasons": ["2023-2024"],
  "markets": ["1x2", "overUnder", "asianHandicap"],
  "overUnderLines": ["2.5"],
  "asianHandicapLines": "all",
  "allBookmakers": true,
  "includeStats": true,
  "onlyWithOdds": false
}
```

```sh
python to_football_data.py cups.json data --split
python to_football_data.py another_league.jsonl results.csv --div E0
```

Python 3.10 or later needs only the standard library, including on Windows. The script accepts gzip too. Use one output file for any competition or split these two cups by season. Omit `--div` to keep the league label elsewhere.

[Champions League and Europa League odds](https://minmaxxxer.dev/gh-ucl)
