"""Convert football-odds-results JSON/JSONL to football-data-style CSV (Python 3.10+)."""
import argparse
import calendar
import csv
import gzip
import json
import math
import re
from contextlib import ExitStack, contextmanager
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from statistics import mean
from tempfile import NamedTemporaryFile

CUPS = {"Champions League": "UCL", "Europa League": "UEL"}
BOOKS = {"B365": "bet365", "BW": "bwin", "BF": "betfair sportsbook", "PS": "pinnacle",
         "WH": "william hill", "1XB": "1xbet", "BFE": "betfair exchange", "BFD": "betfred",
         "BMGM": "betmgm", "BV": "betvictor", "CL": "coral", "LB": "ladbrokes", "IW": "interwetten"}
EXCHANGES = {"betfair exchange", "matchbook", "betdaq", "smarkets"}
ALIASES = {"betfair": "betfair sportsbook", "unibetro": "unibet", "unibetse": "unibet",
           "mozzartbetke": "mozzartbet", "mozzartbetrs": "mozzartbet", "betssonit": "betsson",
           "expektse": "expekt", "expektdk": "expekt", "efortuna": "fortuna", "ifortuna": "fortuna",
           "admiralat": "admiralbet", "betflagit": "betflag", "calientemx": "caliente"}
STATS = {"S": "totalShots", "ST": "shotsOnTarget", "F": "fouls", "C": "corners",
         "Y": "yellowCards", "R": "redCards"}
EXTRA = "Stage Round ExtraTimeHG ExtraTimeAG PenaltiesHG PenaltiesAG Season MatchID".split()


def header(fixtures=False):
    """Keep the selected prefix in its original order, then append the remaining fields."""
    result = "FTHG FTAG FTR HTHG HTAG HTR Referee HS AS HST AST HF AF HC AC HY AY HR AR".split()
    main = ("B365 BFD BMGM BV BW CL LB PS" if fixtures else "B365 BW BF PS WH 1XB").split()
    fields = ["Div", "Date", "Time", "HomeTeam", "AwayTeam"]
    if not fixtures:
        fields.extend(result)
    for c in ("", "C"):
        for b in [*main, "Max", "Avg", "BFE"]:
            fields.extend(b + c + side for side in "HDA")
        for b in ("B365", "P", "Max", "Avg", "BFE"):
            fields.extend(b + c + op + "2.5" for op in "><")
        fields.append("AH" + c + "h")
        for b in ("B365", "P", "Max", "Avg", "BFE"):
            fields.extend(b + c + "AH" + side for side in "HA")
    if fixtures:
        fields.extend(result)
    for b in BOOKS:
        if b not in main and b != "BFE":
            fields.extend(b + c + side for c in ("", "C") for side in "HDA")
    return fields + EXTRA


def records(path):
    """Stream a JSON array or one object per line, optionally gzipped. Reject truncated exports."""
    open_file = gzip.open if path.suffix.lower() == ".gz" else open
    with open_file(path, "rt", encoding="utf-8-sig") as stream:
        first = stream.read(1)
        while first.isspace():
            first = stream.read(1)
        if first != "[":
            if first:
                yield json.loads(first + stream.readline())
            for line in stream:
                if line.strip():
                    yield json.loads(line)
            return
        decoder = json.JSONDecoder()
        buf = ""
        previous = "["
        while True:
            buf = buf.lstrip()
            if not buf:
                buf = stream.read(262144)
                if not buf:
                    raise ValueError("Unclosed JSON array")
                continue
            if buf.startswith("]"):
                if previous == "," or buf[1:].strip() or any(line.strip() for line in stream):
                    raise ValueError("Trailing comma or data after JSON array")
                return
            if previous == "match":
                if not buf.startswith(","):
                    raise ValueError("Missing comma between matches")
                buf, previous = buf[1:], ","
                continue
            try:
                match, end = decoder.raw_decode(buf)
            except json.JSONDecodeError:
                more = stream.read(262144)
                if not more:
                    raise
                buf += more
                continue
            yield match
            buf, previous = buf[end:], "match"


@contextmanager
def output(path, fields):
    """A bad input must not leave a partial CSV in place."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", newline="", delete=False)
    try:
        with temp:
            writer = csv.DictWriter(temp, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            yield writer
        Path(temp.name).replace(path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def british_time(game):
    # UK rules since 1996. Both transitions are at 01:00 UTC on the last Sunday.
    # No system tz database required on Windows.
    if game.get("startTimestamp") is not None:
        utc = datetime.fromtimestamp(int(game["startTimestamp"]), timezone.utc)
    elif game.get("startTime"):
        stamp = datetime.fromisoformat(game["startTime"].replace("Z", "+00:00"))
        utc = stamp.replace(tzinfo=timezone.utc) if stamp.tzinfo is None else stamp.astimezone(timezone.utc)
    else:
        return None, None

    def change(month):
        end = datetime(utc.year, month, 31, 1, tzinfo=timezone.utc)
        return end - timedelta(days=(end.weekday() - calendar.SUNDAY) % 7)

    local = utc + timedelta(hours=int(change(3) <= utc < change(10)))
    return local.strftime("%d/%m/%Y"), local.strftime("%H:%M")


@lru_cache(maxsize=1)
def names():
    with Path(__file__).with_name("team_names.csv").open(encoding="utf-8", newline="") as stream:
        return {r["source_name"]: r for r in csv.DictReader(stream)}


def club(game, side):
    raw = (game.get(side + "Team") or "").strip()
    tag = re.search(r" \(([A-Za-z]{3})\)$", raw)
    label = raw[:tag.start()] if tag else raw
    mapping = names().get(label)
    if mapping and (not tag or tag[1].lower() == mapping["country"].lower()):
        if not game.get(side + "TeamId") or game[side + "TeamId"] == mapping["team_id"]:
            return mapping["football_data_name"]
    return label


def score(text):
    pair = re.fullmatch(r"(\d+)-(\d+)", text or "")
    return (int(pair[1]), int(pair[2])) if pair else (None, None)


def fill_score(row, period, text):
    home, away = score(text)
    if home is not None:
        row[period + "HG"], row[period + "AG"] = home, away
        row[period + "R"] = "H" if home > away else "A" if home < away else "D"


def brand(name):
    key = name.split("(")[0].split(".")[0].strip().casefold()
    return ALIASES.get(key, key)


def quotes(entries, stage, sides):
    """Select a complete vector per brand. Prefer the global listing, then a stable licence."""
    choices = {}
    for entry in entries:
        name = (entry.get("bookmaker") or "").strip()
        if not name or (stage == "last" and entry.get("active") is False):
            continue
        prices = tuple(entry.get(stage + k) for k in sides)
        if not all(isinstance(p, (float, int)) and math.isfinite(p) and p > 1 for p in prices):
            continue
        key = brand(name)
        rank = (name.casefold() != key, name.casefold(), str(entry.get("bookmakerId")), prices)
        if key not in choices or rank < choices[key]:
            choices[key] = rank
    return {key: choice[-1] for key, choice in choices.items()}


def fill_market(row, entries, stage, sides, suffixes, books):
    chosen = quotes(entries, stage, sides)
    fixed = [v for k, v in chosen.items() if k not in EXCHANGES]
    c = "C" if stage == "last" else ""
    for i, suffix in enumerate(suffixes):
        for prefix, book in books.items():
            if book in chosen:
                row[prefix + c + suffix] = chosen[book][i]
        if fixed:
            values = [v[i] for v in fixed]
            row["Max" + c + suffix] = max(values)
            row["Avg" + c + suffix] = round(mean(values), 2)


def convert(game, div=None):
    if not game.get("homeTeam") or not game.get("awayTeam"):
        raise ValueError("Expected homeTeam and awayTeam in a football match")
    date, time = british_time(game)
    league = game.get("league") or game.get("competition")
    cup = CUPS.get(league) if game.get("country") in (None, "Europe") else None
    row = dict(Div=div or cup or league, Date=date, Time=time, HomeTeam=club(game, "home"),
               AwayTeam=club(game, "away"), Stage=game.get("stage"), Round=game.get("round"),
               Season=game.get("season"), MatchID=game.get("matchId"))
    if game.get("status") == "finished":
        fill_score(row, "FT", game.get("regularTimeScore"))
        fill_score(row, "HT", game.get("halfTimeScore"))
        row["ExtraTimeHG"], row["ExtraTimeAG"] = score(game.get("extraTimeScore"))
        row["PenaltiesHG"], row["PenaltiesAG"] = score(game.get("penaltiesScore"))
        # The source supplies only the Match period. It may include extra-time events.
        if not (game.get("extraTimeScore") or game.get("penaltiesScore")
                or game.get("statusDetail") in ("after extra time", "after penalties")):
            stats = game.get("stats") or {}
            for side in ("home", "away"):
                for suffix, field in STATS.items():
                    value = (stats.get(field) or {}).get(side)
                    if suffix == "R" and value is None:
                        value = game.get("redCards" + side.title())
                    row[side[0].upper() + suffix] = value

    odds, consensus = game.get("odds") or {}, game.get("consensus") or {}
    pairs = {"B365": "bet365", "P": "pinnacle", "BFE": "betfair exchange"}
    for stage, source, field in (("opening", "ahLineOpening", "AHh"), ("last", "ahLine", "AHCh")):
        if stage == "last" and game.get("status") != "finished":
            continue
        fill_market(row, odds.get("1x2") or [], stage, "1X2", "HDA", BOOKS)
        totals = [r for r in odds.get("overUnder") or [] if r.get("line") == 2.5]
        fill_market(row, totals, stage, ("Over", "Under"), (">2.5", "<2.5"), pairs)
        line = consensus.get(source)
        if line is not None:
            row[field] = line
            handicaps = [r for r in odds.get("asianHandicap") or [] if r.get("line") == line]
            fill_market(row, handicaps, stage, ("Home", "Away"), ("AHH", "AHA"), pairs)
    return row


def write_csv(source, target, *, split=False, fixtures=False, div=None):
    fields = header(fixtures)
    with ExitStack() as stack:
        writers = {}
        if not split:
            writers[target] = stack.enter_context(output(target, fields))
        for game in records(source):
            row = convert(game, div)
            path = target
            if split:
                season = re.fullmatch(r"(\d{4})[/-]\d{2}(\d{2})", row["Season"] or "")
                if not season or row["Div"] not in CUPS.values():
                    raise ValueError("--split expects the two European cups and a YYYY/YYYY season")
                path = target / f"{row['Div']}_{season[1]}_{season[2]}.csv"
            if path not in writers:
                writers[path] = stack.enter_context(output(path, fields))
            writers[path].writerow(row)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("target", type=Path, help="output CSV, or a directory with --split")
    cli.add_argument("--split", action="store_true", help="separate UCL/UEL seasons")
    cli.add_argument("--fixtures", action="store_true", help="put the newer fixtures header first")
    cli.add_argument("--div", help="set Div for a single competition")
    args = cli.parse_args()
    write_csv(**vars(args))
