"""API-Football から J1 のデータを取ってきて data/raw.json に保存する。

1日あたりの API 呼び出しは 3 回（チーム・日程結果・怪我人）。無料プランの上限（1日100回）に十分収まる。
使い方: API_FOOTBALL_KEY=xxxx python scripts/fetch.py
キーは GitHub の Secrets に入れて使う（ファイルに直接書かない）。
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = "https://v3.football.api-sports.io"
JST = timezone(timedelta(hours=9))
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
NAMES = json.loads((ROOT / "data" / "team_names_ja.json").read_text(encoding="utf-8"))
FINISHED = {"FT", "AET", "PEN"}


def call(path, **params):
    key = os.environ.get("API_FOOTBALL_KEY")
    if not key:
        sys.exit("API_FOOTBALL_KEY が設定されていません")
    url = f"{API}/{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"x-apisports-key": key})
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if body.get("errors"):
        sys.exit(f"API エラー: {body['errors']}")
    return body["response"]


def ja(api_name):
    """API の英語チーム名を、日本語名・略称・チームカラーに変換する（data/team_names_ja.json で編集可）。"""
    low = api_name.lower()
    for key, v in NAMES.items():
        if key in low:
            return v
    return {"name": api_name, "short": api_name[:6], "colors": ["#64748B", "#E2E8F0"]}


def main():
    if CFG.get("data_source") == "manual":
        sys.path.insert(0, str(ROOT / "scripts"))
        import manual  # 手入力運用中は API を呼ばない（無料プランでは今季のデータが取れないため）
        return manual.main()
    league, season = CFG["league_id"], CFG["season"]
    teams_raw = call("teams", league=league, season=season)
    teams = []
    for t in teams_raw:
        info = ja(t["team"]["name"])
        teams.append({"id": str(t["team"]["id"]), "name": info["name"], "short": info["short"], "colors": info["colors"],
                      "stadium": (t.get("venue") or {}).get("name") or ""})
    fixtures = []
    for f in call("fixtures", league=league, season=season, timezone="Asia/Tokyo"):
        m = re.search(r"(\d+)", f["league"].get("round") or "")
        st = f["fixture"]["status"]["short"]
        done = st in FINISHED
        fixtures.append({"id": f["fixture"]["id"], "round": int(m.group(1)) if m else 0, "date": f["fixture"]["date"],
                         "home_id": str(f["teams"]["home"]["id"]), "away_id": str(f["teams"]["away"]["id"]),
                         "status": "FT" if done else st,
                         "home_goals": f["goals"]["home"] if done else None, "away_goals": f["goals"]["away"] if done else None})
    injuries = []
    upcoming = {f["id"] for f in fixtures if f["status"] != "FT"}
    for i in call("injuries", league=league, season=season):
        if i["fixture"]["id"] in upcoming:
            injuries.append({"team_id": str(i["team"]["id"]), "player": i["player"]["name"],
                             "reason": i["player"].get("reason") or "", "status": "欠場見込み" if i["player"].get("type") == "Missing Fixture" else "出場微妙"})
    raw = {"source": "api-football", "season": str(season), "league_name": "J1リーグ",
           "updated_at": datetime.now(JST).isoformat(timespec="minutes"), "teams": teams, "fixtures": fixtures, "injuries": injuries}
    (ROOT / "data" / "raw.json").write_text(json.dumps(raw, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"teams {len(teams)}, fixtures {len(fixtures)}, injuries {len(injuries)}")


if __name__ == "__main__":
    main()
