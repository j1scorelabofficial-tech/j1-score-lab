"""予想モデル: 得点と失点の実績から、各試合のスコア確率を計算する。

考え方（ポアソン分布を使う定番の方法）
1. リーグ全体のホーム平均得点・アウェイ平均得点を出す
2. 各チームの「攻撃力」「守備力」を、リーグ平均との比で出す
   （最近の試合ほど重く、試合数が少ないうちは平均に寄せる）
3. ホームの期待得点 = ホーム平均 × ホームの攻撃力 × アウェイの守備力
4. 期待得点からポアソン分布で 0-0〜7-7 のスコア確率を出す
5. 勝ち・引き分け・負けの確率、一番ありそうなスコア、ランクを決める

使い方: python scripts/model.py   → data/predictions.json
"""
import json
import math
import random
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_GOALS = 7
HALF_LIFE_WEEKS = 60  # 何週間前の試合で重みが半分になるか（過去2シーズンで検証して決定）
SHRINK = 9            # 平均へ寄せる強さ（試合数に換算）
PREV_SEASON_W = 0.75  # 過去のJ1リーグ戦の重み（今季の試合を1としたとき）
# ファイル別の重み。百年構想リーグは今季と同じ1.0が最も当たった（2026/11検証）
HISTORY_WEIGHTS = {"j1_100nen_2026.csv": 1.0}
RHO = 0.05            # 引き分けの補正（Dixon-Coles）。0-0と1-1を少し増やし、1-0と0-1を少し減らす
RESULT_JA = {"W": "勝", "D": "分", "L": "敗"}


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def pois(k, lam):
    return math.exp(-lam) * lam ** k / math.factorial(k)


def load_history():
    """前シーズンまでの結果（data/history/*.csv）。予想の土台に使う。"""
    import csv
    out = []
    for f in sorted((ROOT / "data" / "history").glob("*.csv")):
        for r in csv.DictReader(open(f, encoding="utf-8")):
            out.append({"date": r["日付"] + "T00:00:00+09:00", "home_id": r["ホーム"], "away_id": r["アウェイ"],
                        "home_goals": int(r["ホーム得点"]), "away_goals": int(r["アウェイ得点"]), "status": "FT", "prev": True,
                        "w": HISTORY_WEIGHTS.get(f.name, PREV_SEASON_W)})
    return out


HISTORY = None


def fit(fixtures, upto_round):
    """upto_round の試合より前に終わった試合（前シーズン分を含む）で、チームごとの強さを計算する。
    新しい試合ほど重く（60週で半分）、過去のJ1は0.75倍・百年構想は1倍。試合数が少ないチームは平均に寄せる。"""
    global HISTORY
    if HISTORY is None:
        HISTORY = load_history()
    days = [f["date"] for f in fixtures if f["round"] == upto_round]
    now = datetime.fromisoformat(min(days)) if days else datetime.fromisoformat(max(f["date"] for f in fixtures))
    played = [f for f in fixtures if f["status"] == "FT" and datetime.fromisoformat(f["date"]) < now] + HISTORY
    if not played:
        return None
    def w(f):
        weeks = (now - datetime.fromisoformat(f["date"])).days / 7
        return 0.5 ** (weeks / HALF_LIFE_WEEKS) * (f["w"] if f.get("prev") else 1)
    tw = sum(w(f) for f in played)
    avg_h = sum(w(f) * f["home_goals"] for f in played) / tw
    avg_a = sum(w(f) * f["away_goals"] for f in played) / tw
    avg = (avg_h + avg_a) / 2
    acc = defaultdict(lambda: defaultdict(float))
    for f in played:
        k = w(f)
        h, a = acc[f["home_id"]], acc[f["away_id"]]
        h["gf"] += k * f["home_goals"]; h["ga"] += k * f["away_goals"]; h["n"] += k
        a["gf"] += k * f["away_goals"]; a["ga"] += k * f["home_goals"]; a["n"] += k
    r = {}
    for t, s in acc.items():
        att = (s["gf"] + SHRINK * avg) / ((s["n"] + SHRINK) * avg)
        dfn = (s["ga"] + SHRINK * avg) / ((s["n"] + SHRINK) * avg)
        # ホーム・アウェイ別に分けると試合数が減ってブレるため、検証の結果シーズン全体の値だけを使う
        r[t] = {"att_h": att, "def_h": dfn, "att_a": att, "def_a": dfn, "att": att, "def": dfn}
    return {"avg_h": avg_h, "avg_a": avg_a, "teams": r}


def predict(model, home, away, inj_home=0, inj_away=0):
    one = {"att_h": 1, "def_h": 1, "att_a": 1, "def_a": 1}
    th, ta = model["teams"].get(home, one), model["teams"].get(away, one)
    lh = model["avg_h"] * th["att_h"] * ta["def_a"]
    la = model["avg_a"] * ta["att_a"] * th["def_h"]
    calc = {"avg_h": round(model["avg_h"], 2), "avg_a": round(model["avg_a"], 2),
            "att_h": round(th["att_h"], 2), "def_a": round(ta["def_a"], 2), "att_a": round(ta["att_a"], 2), "def_h": round(th["def_h"], 2)}
    lh *= 0.95 ** inj_home
    la *= 0.95 ** inj_away
    grid = [[pois(i, lh) * pois(j, la) for j in range(MAX_GOALS + 1)] for i in range(MAX_GOALS + 1)]
    grid[0][0] *= 1 - lh * la * RHO; grid[0][1] *= 1 + lh * RHO; grid[1][0] *= 1 + la * RHO; grid[1][1] *= 1 - RHO
    total = sum(map(sum, grid))
    grid = [[p / total for p in row] for row in grid]
    ph = sum(grid[i][j] for i in range(MAX_GOALS + 1) for j in range(MAX_GOALS + 1) if i > j)
    pd = sum(grid[i][i] for i in range(MAX_GOALS + 1))
    pa = 1 - ph - pd
    scores = sorted(((grid[i][j], i, j) for i in range(MAX_GOALS + 1) for j in range(MAX_GOALS + 1)), reverse=True)
    # 予想スコアは「一番多い勝敗」の中で一番ありそうなスコアにする（勝率64%なのに1-1、を防ぐ）
    side = max((ph, "H"), (pd, "D"), (pa, "A"))[1]
    ok = {"H": lambda i, j: i > j, "D": lambda i, j: i == j, "A": lambda i, j: i < j}[side]
    best = next((i, j) for p, i, j in scores if ok(i, j))
    return {"xg_home": round(lh, 2), "xg_away": round(la, 2), "p_home": ph, "p_draw": pd, "p_away": pa,
            "score": best, "top_scores": [(i, j, p) for p, i, j in scores[:5]], "side": side,
            "calc": calc, "grid": [[round(grid[i][j], 4) for j in range(5)] for i in range(5)]}


def team_tables(teams, fixtures):
    st = {t["id"]: {"id": t["id"], "P": 0, "W": 0, "D": 0, "L": 0, "GF": 0, "GA": 0, "Pts": 0,
                    "home": [0, 0, 0], "away": [0, 0, 0], "log": []} for t in teams}
    for f in sorted((f for f in fixtures if f["status"] == "FT"), key=lambda f: f["date"]):
        for tid, gf, ga, venue, opp in ((f["home_id"], f["home_goals"], f["away_goals"], "home", f["away_id"]),
                                         (f["away_id"], f["away_goals"], f["home_goals"], "away", f["home_id"])):
            s = st[tid]
            res = "W" if gf > ga else "D" if gf == ga else "L"
            s["P"] += 1; s["GF"] += gf; s["GA"] += ga; s[res] += 1
            s["Pts"] += {"W": 3, "D": 1, "L": 0}[res]
            s[venue]["WDL".index(res)] += 1
            s["log"].append({"round": f["round"], "res": res, "gf": gf, "ga": ga, "venue": venue, "opp": opp, "fid": f["id"]})
    table = sorted(st.values(), key=lambda s: (-s["Pts"], -(s["GF"] - s["GA"]), -s["GF"], s["id"]))
    for i, s in enumerate(table, 1):
        s["rank"] = i
    return st, table


def streak_unbeaten(log, venue):
    n = 0
    for g in reversed([g for g in log if g["venue"] == venue]):
        if g["res"] == "L":
            break
        n += 1
    return n


def scale(x):
    return max(1, min(99, round(50 * x)))


def abilities(model, s):
    t = model["teams"].get(s["id"], {"att": 1, "def": 1, "att_h": 1, "def_h": 1, "att_a": 1, "def_a": 1})
    last5 = s["log"][-5:]
    ppg5 = sum({"W": 3, "D": 1, "L": 0}[g["res"]] for g in last5) / max(1, len(last5))
    hw, hd, hl = s["home"]; aw, ad, al = s["away"]
    home_ppg = (3 * hw + hd) / max(1, hw + hd + hl)
    away_ppg = (3 * aw + ad) / max(1, aw + ad + al)
    return [
        {"k": "得点力", "v": scale(t["att"])},
        {"k": "守備力", "v": scale(1 / t["def"])},
        {"k": "直近の調子", "v": scale(ppg5 / 1.4)},
        {"k": "ホームの強さ", "v": scale(home_ppg / 1.6)},
        {"k": "アウェイの強さ", "v": scale(away_ppg / 1.1)},
    ]


def key_points(f, st, names, inj, xg=None):
    h, a = st[f["home_id"]], st[f["away_id"]]
    hn, an = names[f["home_id"]], names[f["away_id"]]
    cands = []
    un = streak_unbeaten(h["log"], "home")
    if un >= 3:
        cands.append((un, f"{hn}はホームで{un}試合負けなし"))
    away_games = [g for g in a["log"] if g["venue"] == "away"]
    if away_games:
        avg = sum(g["gf"] for g in away_games) / len(away_games)
        if avg < 1.0:
            cands.append((6 - avg * 3, f"{an}はアウェイで1試合平均{avg:.1f}得点"))
        elif avg >= 1.8:
            cands.append((avg * 2, f"{an}はアウェイでも1試合平均{avg:.1f}得点"))
    p5 = lambda s: sum({"W": 3, "D": 1, "L": 0}[g["res"]] for g in s["log"][-5:])
    d = p5(h) - p5(a)
    if abs(d) >= 5:
        better, worse = (hn, an) if d > 0 else (an, hn)
        cands.append((abs(d), f"直近5試合の勝点は{better}が{max(p5(h), p5(a))}、{worse}は{min(p5(h), p5(a))}"))
    for i in inj:
        if i["team_id"] in (f["home_id"], f["away_id"]) and "欠場" in i["status"]:
            cands.append((5, f"{names[i['team_id']]}は{i['player']}が{i['status'].replace('見込み', '')}の見込み"))
    gap = abs(h["rank"] - a["rank"])
    if gap >= 8:
        cands.append((gap / 2, f"順位は{hn}が{h['rank']}位、{an}が{a['rank']}位"))
    cands.sort(key=lambda c: -c[0])
    pts = [c[1] for c in cands[:3]]
    if len(pts) < 3 and xg:
        pts.append(f"期待得点は{hn} {xg[0]:.1f}、{an} {xg[1]:.1f}")
    return pts


def buffs(f, st, names, inj):
    out = []
    h, a = st[f["home_id"]], st[f["away_id"]]
    un = streak_unbeaten(h["log"], "home")
    if un >= 3:
        out.append({"plus": True, "t": f"ホーム{un}戦負けなし"})
    for i in inj:
        if i["team_id"] in (f["home_id"], f["away_id"]):
            out.append({"plus": False, "t": f"{names[i['team_id']]}の{i['player']}が{i['status']}"})
    return out[:3]


def rank_of(p):
    return "A" if p >= 0.58 else "B" if p >= 0.46 else "C"


def backtest(fixtures, rounds):
    hits = total = exact = 0
    for r in rounds:
        m = fit(fixtures, r)
        if not m:
            continue
        for f in (x for x in fixtures if x["round"] == r and x["status"] == "FT"):
            p = predict(m, f["home_id"], f["away_id"])
            actual = "H" if f["home_goals"] > f["away_goals"] else "D" if f["home_goals"] == f["away_goals"] else "A"
            total += 1
            hits += p["side"] == actual
            exact += p["score"] == (f["home_goals"], f["away_goals"])
    return {"matches": total, "result_hit": round(hits / total, 3) if total else None,
            "exact_hit": round(exact / total, 3) if total else None}


def simulate(model, teams, fixtures, st, inj_count, n=10000, relegation=3, top=3):
    """残りの試合を n 回シミュレーションして、最終順位の確率を出す。"""
    rng = random.Random(42)
    remaining = [f for f in fixtures if f["status"] != "FT"]
    lams = [(f["home_id"], f["away_id"], predict(model, f["home_id"], f["away_id"], inj_count[f["home_id"]], inj_count[f["away_id"]])) for f in remaining]
    lams = [(h, a, p["xg_home"], p["xg_away"]) for h, a, p in lams]
    def pg(lam):
        l, k, q = math.exp(-lam), 0, 1.0
        while True:
            q *= rng.random()
            if q <= l:
                return k
            k += 1
    ids = [t["id"] for t in teams]
    N = len(ids)
    cnt = {t: [0] * N for t in ids}
    pts_sum = {t: 0 for t in ids}
    for _ in range(n):
        pts = {t: st[t]["Pts"] for t in ids}
        gd = {t: st[t]["GF"] - st[t]["GA"] for t in ids}
        gf = {t: st[t]["GF"] for t in ids}
        # チームの実力そのものの不確かさ（今後の好不調）も毎回少しずつ揺らす
        z = {t: rng.gauss(0, 0.15) for t in ids}
        for h, a, lh, la in lams:
            x, y = pg(lh * math.exp(z[h] - z[a])), pg(la * math.exp(z[a] - z[h]))
            gf[h] += x; gf[a] += y; gd[h] += x - y; gd[a] += y - x
            if x > y: pts[h] += 3
            elif x < y: pts[a] += 3
            else: pts[h] += 1; pts[a] += 1
        order = sorted(ids, key=lambda t: (-pts[t], -gd[t], -gf[t], rng.random()))
        for pos, t in enumerate(order):
            cnt[t][pos] += 1
            pts_sum[t] += pts[t]
    out = {}
    for t in ids:
        c = cnt[t]
        out[t] = {"p_title": round(c[0] / n, 4), "p_top": round(sum(c[:top]) / n, 4),
                  "p_releg": round(sum(c[N - relegation:]) / n, 4), "exp_pts": round(pts_sum[t] / n, 1),
                  "exp_rank": round(sum((i + 1) * k for i, k in enumerate(c)) / n, 1),
                  "dist": [round(k / n, 4) for k in c]}
    return {"runs": n, "remaining": len(remaining), "relegation": relegation, "top": top, "teams": out}


def results_by_round(fixtures):
    rounds = {}
    for f in fixtures:
        rounds.setdefault(f["round"], []).append({"id": f["id"], "date": f["date"], "home": f["home_id"], "away": f["away_id"], "venue": f.get("venue", ""), "note": f.get("note", ""),
                                                  "hg": f["home_goals"], "ag": f["away_goals"], "status": f["status"]})
    for v in rounds.values():
        v.sort(key=lambda x: x["date"])
    return rounds


def kicked_off(iso):
    """キックオフ時刻を過ぎたか。時刻未定（00:00）の試合は、その日になったら始まったものとみなす。"""
    try:
        ko = datetime.fromisoformat(iso)
    except ValueError:
        return False
    now = datetime.now(ko.tzinfo) if ko.tzinfo else datetime.now()
    if ko.hour == 0 and ko.minute == 0:
        return now.date() >= ko.date()
    return now >= ko


def update_log(matches, fixtures):
    """試合前の予想を記録し、終わった試合の的中率を出す（サイトには出さず裏で保存）。"""
    path = ROOT / "data" / "prediction_log.json"
    log = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    status = {str(f["id"]): f for f in fixtures}
    for m in matches:
        f = status[str(m["id"])]
        if f["status"] != "FT" and not kicked_off(f["date"]):  # キックオフ前だけ最新の予想で上書き（試合が始まったら記録を固定）
            side = max((m["p_home"], "H"), (m["p_draw"], "D"), (m["p_away"], "A"))[1]
            log[str(m["id"])] = {"score": m["score"], "side": side, "rank": m["rank"], "made_at": datetime.now().isoformat(timespec="minutes")}
            # 試合後もページを残すため、試合前の予想をまるごと保存しておく（試合が始まったら上書きしない）
            arc = ROOT / "data" / "archive"
            arc.mkdir(parents=True, exist_ok=True)
            keep = {k: m[k] for k in ("id", "round", "date", "home", "away", "venue", "note", "p_home", "p_draw", "p_away", "score", "xg", "top_scores", "points", "rank") if k in m}
            keep["made_at"] = datetime.now().isoformat(timespec="minutes")
            (arc / f"{m['id']}.json").write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
    hits = exact = n = 0
    for fid, p in log.items():
        f = status.get(fid)
        if not f or f["status"] != "FT":
            continue
        actual = "H" if f["home_goals"] > f["away_goals"] else "D" if f["home_goals"] == f["away_goals"] else "A"
        n += 1; hits += p["side"] == actual; exact += list(p["score"]) == [f["home_goals"], f["away_goals"]]
    path.write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"matches": n, "result_hit": round(hits / n, 3) if n else None, "exact_hit": round(exact / n, 3) if n else None}


def main():
    raw = load("data/raw.json")
    cfg = load("config.json")
    teams, fixtures, inj = raw["teams"], raw["fixtures"], raw.get("injuries", [])
    names = {t["id"]: t["short"] for t in teams}
    st, table = team_tables(teams, fixtures)
    upcoming = sorted((f for f in fixtures if f["status"] != "FT"), key=lambda f: f["date"])
    # 「今節」= 未消化の試合が半分以上残っている最初の節（延期された1〜2試合だけの節は今節にしない）
    left = defaultdict(int)
    for f in upcoming:
        left[f["round"]] += 1
    next_round = min((r for r, k in left.items() if k >= 5), default=upcoming[0]["round"] if upcoming else max(f["round"] for f in fixtures))
    last_day = max((f["date"] for f in upcoming if f["round"] == next_round), default="")
    model = fit(fixtures, next_round)
    inj_count = defaultdict(int)
    for i in inj:
        if "欠場" in i["status"]:
            inj_count[i["team_id"]] += 1

    matches = []
    # 今節の試合＋今節の最終日までに行われる延期分の試合
    for f in (x for x in upcoming if x["round"] == next_round or (x["round"] < next_round and x["date"] <= last_day)):
        p = predict(model, f["home_id"], f["away_id"], inj_count[f["home_id"]], inj_count[f["away_id"]])
        h2h = [g for g in fixtures if g["status"] == "FT" and {g["home_id"], g["away_id"]} == {f["home_id"], f["away_id"]}]
        matches.append({
            "id": f["id"], "round": f["round"], "date": f["date"], "home": f["home_id"], "away": f["away_id"], "venue": f.get("venue", ""), "note": f.get("note", ""),
            "p_home": round(p["p_home"], 3), "p_draw": round(p["p_draw"], 3), "p_away": round(p["p_away"], 3),
            "score": p["score"], "xg": [p["xg_home"], p["xg_away"]], "calc": p["calc"], "grid": p["grid"],
            "top_scores": [{"s": f"{i}–{j}", "p": round(q, 3), "side": "H" if i > j else "D" if i == j else "A"} for i, j, q in p["top_scores"]],
            "confidence": round(max(p["p_home"], p["p_draw"], p["p_away"]), 3),
            "points": key_points(f, st, names, inj, (p["xg_home"], p["xg_away"])), "buffs": buffs(f, st, names, inj),
            "abilities": [abilities(model, st[f["home_id"]]), abilities(model, st[f["away_id"]])],
            "h2h": [{"date": g["date"][:10], "home": g["home_id"], "away": g["away_id"], "hg": g["home_goals"], "ag": g["away_goals"]} for g in h2h],
            "injuries": [i for i in inj if i["team_id"] in (f["home_id"], f["away_id"])],
        })
    matches.sort(key=lambda m: -m["confidence"])
    for i, m in enumerate(matches):
        m["rank"] = "S" if i == 0 and m["confidence"] >= 0.5 else rank_of(m["confidence"])

    team_out = {}
    for t in teams:
        s = st[t["id"]]
        nxt = next((f for f in upcoming if t["id"] in (f["home_id"], f["away_id"])), None)
        team_out[t["id"]] = {**t, **{k: s[k] for k in ("P", "W", "D", "L", "GF", "GA", "Pts", "rank", "home", "away")},
                             "last5": [{**g, "res_ja": RESULT_JA[g["res"]]} for g in s["log"][-5:]][::-1],
                             "goals_by_round": [{"round": g["round"], "gf": g["gf"]} for g in s["log"][-10:]],
                             "abilities": abilities(model, s), "next": nxt and nxt["id"]}

    played_rounds = sorted({f["round"] for f in fixtures if f["status"] == "FT"})
    acc = backtest(fixtures, played_rounds)
    acc["live"] = update_log(matches, fixtures)
    acc["visible"] = bool(cfg.get("show_accuracy")) and (acc["result_hit"] or 0) >= cfg.get("accuracy_show_threshold", 1)

    out = {"generated_at": datetime.now().isoformat(timespec="minutes"), "data_updated_at": raw["updated_at"],
           "season": raw["season"], "league_name": raw["league_name"], "source": raw.get("source"),
           "round": next_round, "matches": matches, "teams": team_out,
           "standings": [{"id": s["id"], **{k: s[k] for k in ("rank", "P", "W", "D", "L", "GF", "GA", "Pts")},
                          "form": [g["res"] for g in s["log"][-5:]]} for s in table],
           "accuracy": acc,
           "simulation": simulate(model, teams, fixtures, st, inj_count, relegation=cfg.get("relegation_spots", 3), top=cfg.get("top_spots", 3)),
           "rounds": results_by_round(fixtures)}
    (ROOT / "data" / "predictions.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"round {next_round}: {len(matches)} matches; backtest {acc}")


if __name__ == "__main__":
    main()
