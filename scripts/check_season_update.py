"""
check_season_update.py  --  the gate that makes the daily season-data run go
RED when a game day did not make it into the data.

Before December 2026 nothing checked this. The daily crews job stayed green all
through November and December while no 2026-27 game ever reached
source-data/games.csv.gz, because no job was adding them at all.

    python scripts/check_season_update.py --date 2026-12-16

Asks ESPN's scoreboard (the same source fetch_espn_seasons.py reads) which NBA
games on --date are FINAL, then looks for each one in games.csv.gz and
officials.csv.gz. Exit status:

    0  not a game day (no final NBA games), or every final game is in the
       data with its officials
    1  a game day whose final games are missing from the data, or present
       without officials -- the run failed to add them
    2  ESPN could not be read, so nothing can be confirmed (also red)

Writes a short Markdown report to stdout, for the job summary. Reads only;
changes no file.
"""

import argparse
import csv
import gzip
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
sys.path.insert(0, os.path.join(SCRIPT_DIR, "local"))

import fetch_espn_seasons as espn  # noqa: E402  (same endpoints and filters as the fetch)

WANTED_TYPES = {2, 3, 5}


def final_games(date_iso):
    """ESPN event ids of the final NBA games (RS, play-in, playoffs) on date."""
    sb = espn.get_json(espn.SCOREBOARD_URL, {"dates": date_iso.replace("-", "")})
    out = []
    for ev in sb.get("events", []):
        stype = int((ev.get("season") or {}).get("type", 0) or 0)
        if stype not in WANTED_TYPES and not espn.is_play_in(ev):
            continue
        row, _ = espn.parse_game_row(ev, "")
        if row is None:
            continue
        if (row["home_team_abbr"] not in espn.ALLOWED_TRICODES
                or row["away_team_abbr"] not in espn.ALLOWED_TRICODES):
            continue  # exhibition
        status = ((ev.get("status") or {}).get("type")) or {}
        if status.get("completed") or status.get("state") == "post":
            out.append((row["game_id"], row["away_team_abbr"], row["home_team_abbr"]))
    return out


def column_values(path, column):
    with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as f:
        return {r[column] for r in csv.DictReader(f)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True, help="Game date YYYY-MM-DD (US Eastern)")
    a = ap.parse_args()

    print("### Season data check for %s\n" % a.date)
    try:
        games = final_games(a.date)
    except Exception as exc:  # noqa: BLE001
        print("ESPN scoreboard could not be read: %s\n" % exc)
        print("**FAIL**: nothing can be confirmed for this date.")
        return 2

    if not games:
        print("No final NBA games on %s: not a game day. **PASS**" % a.date)
        return 0

    in_games = column_values(espn.GAMES_PATH, "game_id")
    with_refs = column_values(espn.OFFICIALS_PATH, "game_id")
    missing = [g for g in games if g[0] not in in_games]
    no_refs = [g for g in games if g[0] in in_games and g[0] not in with_refs]

    print("| | Games |\n|---|---|")
    print("| Final on ESPN | %d |" % len(games))
    print("| In games.csv.gz | %d |" % (len(games) - len(missing)))
    print("| With officials | %d |\n" % (len(games) - len(missing) - len(no_refs)))
    for gid, away, home in missing:
        print("- missing: %s @ %s (ESPN %s)" % (away, home, gid))
    for gid, away, home in no_refs:
        print("- no officials: %s @ %s (ESPN %s)" % (away, home, gid))
    if missing or no_refs:
        print("\n**FAIL**: %s was a game day and its games are not all in the data." % a.date)
        return 1
    print("**PASS**: every final game on %s is in the data with its officials." % a.date)
    return 0


if __name__ == "__main__":
    sys.exit(main())
