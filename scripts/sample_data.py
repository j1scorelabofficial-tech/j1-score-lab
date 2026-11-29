"""実在クラブ名＋架空の成績でサンプルデータを作る（API キーがなくてもサイトを試せるようにするため）。

使い方: python scripts/sample_data.py
出力:   data/raw.json
"""
import json
import math
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JST = timezone(timedelta(hours=9))

# 色は [ユニフォーム（シャツ）, パンツ] のホーム1stの色
TEAMS = [
    ("kashima", "鹿島アントラーズ", "鹿島", ["#B5121B", "#B5121B"], "メルカリスタジアム"),
    ("mito", "水戸ホーリーホック", "水戸", ["#0B3B8C", "#0B3B8C"], "水戸信用金庫スタジアム"),
    ("urawa", "浦和レッズ", "浦和", ["#E60012", "#FFFFFF"], "埼玉スタジアム2002"),
    ("chiba", "ジェフユナイテッド千葉", "千葉", ["#FFE100", "#00843D"], "フクダ電子アリーナ"),
    ("kashiwa", "柏レイソル", "柏", ["#FFE100", "#111111"], "三協フロンテア柏スタジアム"),
    ("fctokyo", "FC東京", "FC東京", ["#1C3F94", "#1C3F94"], "味の素スタジアム"),
    ("verdy", "東京ヴェルディ", "東京V", ["#00843D", "#00843D"], "味の素スタジアム"),
    ("machida", "FC町田ゼルビア", "町田", ["#0A3A9A", "#0A3A9A"], "町田GIONスタジアム"),
    ("kawasaki", "川崎フロンターレ", "川崎F", ["#3FB2E8", "#111111"], "Uvanceとどろきスタジアム by Fujitsu"),
    ("marinos", "横浜F・マリノス", "横浜FM", ["#0B3B8C", "#FFFFFF"], "日産スタジアム"),
    ("shimizu", "清水エスパルス", "清水", ["#F39800", "#F39800"], "IAIスタジアム日本平"),
    ("nagoya", "名古屋グランパス", "名古屋", ["#D40C1D", "#D40C1D"], "豊田スタジアム"),
    ("kyoto", "京都サンガF.C.", "京都", ["#7B1D7E", "#7B1D7E"], "サンガスタジアム by KYOCERA"),
    ("gamba", "ガンバ大阪", "G大阪", ["#003F98", "#111111"], "パナソニック スタジアム 吹田"),
    ("cerezo", "セレッソ大阪", "C大阪", ["#E8488C", "#1B2A6B"], "YANMAR HANASAKA STADIUM"),
    ("vissel", "ヴィッセル神戸", "神戸", ["#9B1B30", "#9B1B30"], "ノエビアスタジアム神戸"),
    ("okayama", "ファジアーノ岡山", "岡山", ["#A6192E", "#A6192E"], "JFE晴れの国スタジアム"),
    ("hiroshima", "サンフレッチェ広島", "広島", ["#5B2D86", "#5B2D86"], "エディオンピースウイング広島"),
    ("fukuoka", "アビスパ福岡", "福岡", ["#1B2A6B", "#1B2A6B"], "ベスト電器スタジアム"),
    ("nagasaki", "V・ファーレン長崎", "長崎", ["#0E4DA4", "#0E4DA4"], "PEACE STADIUM Connected by SoftBank"),
]

PLAYED_ROUNDS = 14
TOTAL_ROUNDS = 38  # ホーム＆アウェイの総当たり2回戦


def poisson(lam, rng):
    l, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= l:
            return k
        k += 1


def round_robin(ids):
    """円形方式の総当たり日程。"""
    ids = list(ids)
    n = len(ids)
    rounds = []
    for r in range(n - 1):
        pairs = []
        for i in range(n // 2):
            a, b = ids[i], ids[n - 1 - i]
            pairs.append((a, b) if (r + i) % 2 == 0 else (b, a))
        rounds.append(pairs)
        ids = [ids[0]] + [ids[-1]] + ids[1:-1]
    return rounds


def main():
    if json.loads((ROOT / "config.json").read_text(encoding="utf-8")).get("data_source") == "manual":
        import manual  # 手入力運用中はサンプルではなく手入力ファイルを使う
        return manual.main()
    rng = random.Random(15)
    strength = {t[0]: (rng.uniform(-0.35, 0.35), rng.uniform(-0.3, 0.3)) for t in TEAMS}
    start = datetime(2026, 8, 29, 19, 0, tzinfo=JST)
    fixtures = []
    fid = 1000
    first = round_robin([t[0] for t in TEAMS])
    schedule = first + [[(a, h) for h, a in pairs] for pairs in first]
    for r, pairs in enumerate(schedule[:TOTAL_ROUNDS], start=1):
        base = start + timedelta(days=7 * (r - 1))
        for i, (h, a) in enumerate(pairs):
            kickoff = base + timedelta(days=(i // 5), hours=-5 + (i % 5))
            fid += 1
            fx = {"id": fid, "round": r, "date": kickoff.isoformat(), "home_id": h, "away_id": a,
                  "status": "NS", "home_goals": None, "away_goals": None}
            if r <= PLAYED_ROUNDS:
                lam_h = math.exp(0.25 + strength[h][0] + strength[a][1] + 0.2)
                lam_a = math.exp(0.25 + strength[a][0] + strength[h][1] - 0.1)
                fx.update(status="FT", home_goals=poisson(lam_h, rng), away_goals=poisson(lam_a, rng))
            fixtures.append(fx)
    data = {
        "source": "sample",
        "season": "2026-27",
        "league_name": "J1リーグ",
        "updated_at": datetime(2026, 12, 4, 6, 0, tzinfo=JST).isoformat(),
        "teams": [{"id": i, "name": n, "short": s, "colors": c, "stadium": st} for i, n, s, c, st in TEAMS],
        "fixtures": fixtures,
        "injuries": [
            {"team_id": "TEAM_A", "player": "FW 背番号9", "reason": "太もも", "status": "欠場見込み"},
            {"team_id": "TEAM_B", "player": "DF 背番号4", "reason": "足首", "status": "出場微妙"},
            {"team_id": "TEAM_C", "player": "MF 背番号8", "reason": "出場停止", "status": "欠場"},
        ],
    }
    # サンプルの怪我人は、次節に試合があるチームに割り当てる
    nxt = [f for f in fixtures if f["round"] == PLAYED_ROUNDS + 1]
    picks = [nxt[0]["away_id"], nxt[1]["home_id"], nxt[2]["away_id"]]
    for i, tid in zip(data["injuries"], picks):
        i["team_id"] = tid
    out = ROOT / "data" / "raw.json"
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {out} ({len(fixtures)} fixtures)")


if __name__ == "__main__":
    main()
