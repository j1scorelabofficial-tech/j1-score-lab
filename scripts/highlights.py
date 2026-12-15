"""試合ページの「見どころ」を、データだけから自動で作る。
数字はすべて data/predictions.json と data/raw.json と過去の対戦（all_results）から計算し、
人の推測は入れない。条件に当てはまったものだけを、目立つ順に最大4つ返す。"""


def _season_results(raw, tid, before):
    """今季、before（ISO日時）より前に終わった tid の試合（新しい順）。W/D/L と得失点。"""
    out = []
    for f in raw["fixtures"]:
        if f["status"] != "FT" or f["date"] >= before or tid not in (f["home_id"], f["away_id"]):
            continue
        gf, ga = (f["home_goals"], f["away_goals"]) if f["home_id"] == tid else (f["away_goals"], f["home_goals"])
        out.append({"date": f["date"], "gf": gf, "ga": ga, "res": "W" if gf > ga else "D" if gf == ga else "L"})
    return sorted(out, key=lambda x: x["date"], reverse=True)


def _streak(rs):
    """今の連続記録。(種類, 試合数)。種類は 連勝/連敗/負けなし/勝ちなし。"""
    if not rs:
        return None, 0
    def run(ok):
        n = 0
        for r in rs:
            if not ok(r["res"]):
                break
            n += 1
        return n
    for kind, ok in (("連勝", lambda x: x == "W"), ("連敗", lambda x: x == "L")):
        n = run(ok)
        if n >= 3:
            return kind, n
    for kind, ok in (("試合負けなし", lambda x: x != "L"), ("試合勝ちなし", lambda x: x != "W")):
        n = run(ok)
        if n >= 4:
            return kind, n
    return None, 0


def _rank_of(teams, tid, key, low_is_good):
    vals = sorted((t[key] for t in teams.values()), reverse=not low_is_good)
    return vals.index(teams[tid][key]) + 1


def highlights(m, D, raw, h2h_games):
    """m = predictions.json の1試合。h2h_games = この2チームの過去の対戦（新しい順、試合前のものだけ）。"""
    T = D["teams"]
    h, a = m["home"], m["away"]
    nm = {h: T[h]["short"], a: T[a]["short"]}
    items = []  # (目立ち度, 文)

    # 1) 今の連続記録
    for tid in (h, a):
        kind, n = _streak(_season_results(raw, tid, m["date"]))
        if kind:
            items.append((40 + n * 3, f"{nm[tid]}は今季、{n}{kind}中です。" if kind in ("連勝", "連敗") else f"{nm[tid]}は今季、{n}{kind}が続いています。"))

    # 2) 直近5試合の守備・攻撃
    for tid in (h, a):
        rs = _season_results(raw, tid, m["date"])[:5]
        if len(rs) < 5:
            continue
        ga, gf = sum(r["ga"] for r in rs), sum(r["gf"] for r in rs)
        cs = sum(1 for r in rs if r["ga"] == 0)
        if ga <= 3:
            items.append((45 - ga * 3, f"{nm[tid]}は直近5試合の失点が{ga}だけ" + (f"（うち{cs}試合は無失点）。" if cs >= 2 else "。")))
        elif ga >= 11:
            items.append((40, f"{nm[tid]}は直近5試合で{ga}失点と、守備が崩れています。"))
        if gf >= 11:
            items.append((40, f"{nm[tid]}は直近5試合で{gf}得点と、攻撃が好調です。"))
        elif gf <= 2:
            items.append((38, f"{nm[tid]}は直近5試合で{gf}得点と、点が取れていません。"))

    # 3) 今季の得点・失点のリーグ順位（上位3か下位3）
    n_t = len(T)
    for tid in (h, a):
        r_gf = _rank_of(T, tid, "GF", False)
        r_ga = _rank_of(T, tid, "GA", True)
        if r_gf <= 3:
            items.append((30, f"{nm[tid]}の今季の得点{T[tid]['GF']}はリーグ{r_gf}位タイの多さです。" if _tie(T, "GF", tid) else f"{nm[tid]}の今季の得点{T[tid]['GF']}はリーグ{r_gf}位です。"))
        if r_ga <= 3:
            items.append((30, f"{nm[tid]}の今季の失点{T[tid]['GA']}はリーグ{r_ga}位タイの少なさです。" if _tie(T, "GA", tid) else f"{nm[tid]}の今季の失点{T[tid]['GA']}はリーグで{r_ga}番目に少ない数字です。"))
        if r_ga >= n_t - 2 and not _tie(T, "GA", tid):
            items.append((28, f"{nm[tid]}の今季の失点{T[tid]['GA']}は、リーグで{n_t - r_ga + 1}番目に多い数字です。"))

    # 4) 過去の対戦（2024年以降）
    g = h2h_games
    if len(g) >= 3:
        d = sum(1 for x in g if x["hg"] == x["ag"])
        def winner(x):
            return None if x["hg"] == x["ag"] else (x["home"] if x["hg"] > x["ag"] else x["away"])
        w0 = winner(g[0])
        run = 0
        for x in g:
            if winner(x) != w0:
                break
            run += 1
        if w0 and run >= 2:
            items.append((35 + run * 2, f"直近の対戦は{nm.get(w0, '')}が{run}連勝しています（2024年以降）。"))
        elif w0 is None and run >= 2:
            items.append((35 + run * 2, f"直近の対戦は{run}試合続けて引き分けです（2024年以降）。"))
        if d == 0 and len(g) >= 4:
            items.append((33, f"2024年以降の{len(g)}試合は、一度も引き分けがありません。"))
        tg = sum(x["hg"] + x["ag"] for x in g) / len(g)
        if tg >= 3.5:
            items.append((30, f"2024年以降の{len(g)}試合は、1試合平均{tg:.1f}点の点の取り合いです。"))
        elif tg <= 1.6:
            items.append((30, f"2024年以降の{len(g)}試合は、1試合平均{tg:.1f}点のロースコアです。"))

    # 5) 順位がかかっている（優勝・降格の確率）
    sim = D.get("simulation", {}).get("teams", {})
    for tid in (h, a):
        s = sim.get(tid, {})
        if s.get("p_title", 0) >= 0.05:
            items.append((36, f"{nm[tid]}は優勝の確率{round(s['p_title'] * 100)}%（シーズン予想）。優勝争いに残るための一戦です。"))
        if s.get("p_releg", 0) >= 0.10:
            items.append((36, f"{nm[tid]}は降格の確率{round(s['p_releg'] * 100)}%（シーズン予想）。残留争いの大事な一戦です。"))

    # 同じチームの話が続きすぎないよう、目立つ順に並べて最大4つ
    items.sort(key=lambda x: -x[0])
    out, seen = [], set()
    for sc, t in items:
        if t in seen:
            continue
        seen.add(t)
        out.append(t)
        if len(out) == 4:
            break
    return out


def _tie(T, key, tid):
    return sum(1 for t in T.values() if t[key] == T[tid][key]) > 1
