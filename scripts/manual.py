"""手入力ファイルから data/raw.json を作る（無料で運用するためのデータ入口）。

読むファイル（すべて data/input/ の中）:
  schedule.csv  … シーズン全380試合の日程（基本は触らなくてOK。日程変更があったときだけ直す）
  results.txt   … 試合結果。1試合1行で「ホーム 2-1 アウェイ」と書き足していく
  injuries.txt  … 欠場者（任意）。1人1行で「チーム 選手名 欠場 理由」

入力ミスがあると、どの行が悪いかを日本語で表示して止まる（サイトは前日のまま残る）。
使い方: python scripts/manual.py
"""
import csv
import json
import re
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from sample_data import TEAMS  # noqa: E402  チーム名・色・ホームスタジアムの一覧

JST = timezone(timedelta(hours=9))
INP = ROOT / "data" / "input"

# 書き方のゆれを吸収するための別名（全角・半角の違いは自動でそろえる）
ALIASES = {
    "kashima": ["鹿島", "鹿島アントラーズ", "アントラーズ"],
    "mito": ["水戸", "水戸ホーリーホック", "ホーリーホック"],
    "urawa": ["浦和", "浦和レッズ", "レッズ", "浦和レッドダイヤモンズ"],
    "chiba": ["千葉", "ジェフ", "ジェフ千葉", "ジェフユナイテッド千葉", "jef千葉"],
    "kashiwa": ["柏", "柏レイソル", "レイソル"],
    "fctokyo": ["fc東京", "東京", "f東京"],
    "verdy": ["東京v", "東京ヴェルディ", "ヴェルディ", "東京ヴ"],
    "machida": ["町田", "fc町田ゼルビア", "町田ゼルビア", "ゼルビア"],
    "kawasaki": ["川崎f", "川崎", "川崎フロンターレ", "フロンターレ"],
    "marinos": ["横浜fm", "横浜f・マリノス", "横浜fマリノス", "マリノス", "横浜"],
    "shimizu": ["清水", "清水エスパルス", "エスパルス"],
    "nagoya": ["名古屋", "名古屋グランパス", "グランパス"],
    "kyoto": ["京都", "京都サンガ", "京都サンガf.c.", "サンガ"],
    "gamba": ["g大阪", "ガンバ大阪", "ガンバ"],
    "cerezo": ["c大阪", "セレッソ大阪", "セレッソ"],
    "vissel": ["神戸", "ヴィッセル神戸", "ヴィッセル"],
    "okayama": ["岡山", "ファジアーノ岡山", "ファジアーノ"],
    "hiroshima": ["広島", "サンフレッチェ広島", "サンフレッチェ"],
    "fukuoka": ["福岡", "アビスパ福岡", "アビスパ"],
    "nagasaki": ["長崎", "v・ファーレン長崎", "vファーレン長崎", "v長崎", "ファーレン"],
}


def norm(s):
    return unicodedata.normalize("NFKC", s).strip().lower().replace(" ", "").replace("　", "")


NAME2ID = {norm(a): tid for tid, names in ALIASES.items() for a in names}
SHORT = {t[0]: t[2] for t in TEAMS}
errors = []


def team(name, where):
    tid = NAME2ID.get(norm(name))
    if not tid:
        errors.append(f"{where}: チーム名「{name}」がわかりません（例: 鹿島 / 浦和 / FC東京 / 東京V / 川崎F / 横浜FM / G大阪 / C大阪）")
    return tid


def lines(path):
    if not path.exists():
        return []
    out = []
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        s = unicodedata.normalize("NFKC", raw).strip()
        if s and not s.startswith("#"):
            out.append((n, s))
    return out


def main():
    fixtures, by_pair = [], {}
    with open(INP / "schedule.csv", encoding="utf-8") as f:
        for n, r in enumerate(csv.DictReader(f), 2):
            h, a = team(r["ホーム"], f"schedule.csv {n}行目"), team(r["アウェイ"], f"schedule.csv {n}行目")
            if not (h and a):
                continue
            tm = (r.get("時刻") or "").strip() or "00:00"  # 00:00 は「時刻未定」の印
            fx = {"id": f"{h}-{a}", "round": int(r["節"]), "date": f"{r['日付'].strip()}T{tm}:00+09:00",
                  "home_id": h, "away_id": a, "venue": (r.get("会場") or "").strip(), "note": (r.get("備考") or "").strip(),
                  "status": "NS", "home_goals": None, "away_goals": None}
            fixtures.append(fx)
            by_pair[(h, a)] = fx

    today = (datetime.now(JST) + timedelta(days=1)).date().isoformat()  # 時差や深夜の入力を考えて1日だけ余裕を持たせる
    pat = re.compile(r"^(.+?)\s*(\d+)\s*[-ー―‐−–—~〜対]\s*(\d+)\s*(.+)$")
    for n, s in lines(INP / "results.txt"):
        where = f"results.txt {n}行目「{s}」"
        m = pat.match(s)
        if not m:
            errors.append(f"{where}: 「ホーム 2-1 アウェイ」の形で書いてください")
            continue
        h, a = team(m.group(1), where), team(m.group(4), where)
        if not (h and a):
            continue
        hg, ag = int(m.group(2)), int(m.group(3))
        fx = by_pair.get((h, a))
        if not fx:
            errors.append(f"{where}: この組み合わせの試合が日程にありません")
            continue
        # 総当たり2回戦なので「逆の組み合わせ」も必ず日程にある。先の日付の試合に結果が入ったら、ホームとアウェイの書き間違いとみなす
        if fx["date"][:10] > today:
            errors.append(f"{where}: この試合（第{fx['round']}節 {fx['date'][5:7].lstrip('0')}/{fx['date'][8:10].lstrip('0')}予定）はまだ先です。"
                          f"ホームとアウェイが逆かもしれません（左がホーム）。日程が変わった場合は schedule.csv の日付も直してください")
            continue
        fx.update(status="FT", home_goals=hg, away_goals=ag)  # 同じ試合を2回書いたら下の行が優先

    injuries = []
    upcoming_teams = {t for f in fixtures if f["status"] != "FT" for t in (f["home_id"], f["away_id"])}
    for n, s in lines(INP / "injuries.txt"):
        where = f"injuries.txt {n}行目「{s}」"
        p = s.split()
        if len(p) < 3:
            errors.append(f"{where}: 「チーム 選手名 欠場 理由」の形で書いてください（理由は省略OK）")
            continue
        tid = team(p[0], where)
        state = p[2]
        if state not in ("欠場", "微妙"):
            errors.append(f"{where}: 3つ目は「欠場」か「微妙」にしてください")
            continue
        if tid and tid in upcoming_teams:
            injuries.append({"team_id": tid, "player": p[1], "reason": " ".join(p[3:]) or "理由非公表",
                             "status": "欠場見込み" if state == "欠場" else "出場微妙"})

    if errors:
        print("入力ファイルに直してほしい所があります（サイトは前日のまま残っています）:")
        for x in errors:
            print(" ・" + x)
        sys.exit(1)

    teams = [{"id": tid, "name": name, "short": short, "colors": colors, "stadium": stadium}
             for tid, name, short, colors, stadium in TEAMS]
    raw = {"source": "manual", "season": "2026/27", "league_name": "J1リーグ",
           "updated_at": datetime.now(JST).isoformat(timespec="minutes"),
           "teams": teams, "fixtures": fixtures, "injuries": injuries}
    (ROOT / "data" / "raw.json").write_text(json.dumps(raw, ensure_ascii=False, indent=1), encoding="utf-8")
    done = sum(f["status"] == "FT" for f in fixtures)
    print(f"試合 {len(fixtures)}（結果入力済み {done}）・欠場者 {len(injuries)}")
    try:  # 検証用：Football LAB のシュート数などを集める（予想には使わない・失敗しても無視）
        import flstats
        flstats.main()
    except Exception as e:  # noqa
        print(f"Football LAB の取得をスキップ: {e}")


if __name__ == "__main__":
    main()
