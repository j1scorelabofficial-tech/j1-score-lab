"""終わった試合ページの振り返り欄（表示だけ。予想の計算はしない）。
・試合前の見どころ・順位・確率は、当時サイトに出していた内容を data/match_review.json に写したもの。ここでは書き換えない。
・それ以外の文は、data/archive の試合前の予想と、今季の試合結果から数える。"""
import highlights as _hl


def _pc(x):
    return f"{round(x * 100)}%"


def _streak_line(name, before, res):
    """試合前の連続記録が、この試合で伸びたか止まったか。"""
    kind, n = _hl._streak(before)
    if not kind:
        return None
    keep = {"連勝": "W", "連敗": "L", "試合負けなし": "WD", "試合勝ちなし": "DL"}[kind]
    if res in keep:
        return f"{name}の{kind.replace('試合', '')}は{n + 1}試合に伸びました。"
    return f"{name}の{n}{kind}は、この試合で止まりました。"


def review_lines(m, x, T, raw):
    """結果と試合前の予想の差。(予想との差, この試合で動いた記録) の2つのリスト。"""
    h, a = m["home"], m["away"]
    nm = {h: T[h]["short"], a: T[a]["short"]}
    lab = {"H": f"{nm[h]}の勝ち", "D": "引き分け", "A": f"{nm[a]}の勝ち"}
    p = {"H": m["p_home"], "D": m["p_draw"], "A": m["p_away"]}
    side = max((m["p_home"], "H"), (m["p_draw"], "D"), (m["p_away"], "A"))[1]
    hg, ag = x["hg"], x["ag"]
    act = "H" if hg > ag else "D" if hg == ag else "A"
    diff = []
    if act == side:
        diff.append(f"実際の結果は{lab[act]}で、試合前に最も可能性が高いと予想していた結果（{_pc(p[act])}）でした。")
    else:
        diff.append(f"試合前に最も可能性が高いと予想していたのは「{lab[side]}」（{_pc(p[side])}）でした。実際の結果は{lab[act]}で、試合前の{lab[act]}の予想確率は{_pc(p[act])}でした。")
    diff.append(f"当サイトの予想上の期待得点は、{nm[h]}{m['xg'][0]:.2f}、{nm[a]}{m['xg'][1]:.2f}でした。実際の得点は{nm[h]}{hg}、{nm[a]}{ag}でした。")
    s = next(((i, t["p"]) for i, t in enumerate(m["top_scores"], 1) if t["s"] == f"{hg}–{ag}"), None)
    diff.append(f"{hg}–{ag}は、試合前の確率が{s[0]}番目に高いスコア（{_pc(s[1])}）でした。" if s and s[0] > 1 else
                f"{hg}–{ag}は、試合前にいちばん確率が高かったスコア（{_pc(s[1])}）でした。" if s else
                f"{hg}–{ag}は、試合前の確率が高い上位5つのスコアに入っていませんでした。")
    rec = []
    for tid, gf, ga in ((h, hg, ag), (a, ag, hg)):
        before = _hl._season_results(raw, tid, m["date"])
        res = "W" if gf > ga else "D" if gf == ga else "L"
        t = _streak_line(nm[tid], before, res)
        if t:
            rec.append(t)
        last = before[:5]
        if len(last) == 5:
            c = sum(r["ga"] for r in last)
            if ga >= 3 and ga >= c:
                rec.append(f"{nm[tid]}は試合前のリーグ戦5試合で合計{c}失点でしたが、この1試合で{ga}失点しました。")
        if before and gf >= 4:
            mx = max(r["gf"] for r in before)
            if gf > mx:
                rec.append(f"{nm[tid]}の{gf}得点は、この時点で{nm[tid]}の今季リーグ戦の1試合最多得点でした。")
            elif gf == mx:
                rec.append(f"{nm[tid]}の{gf}得点は、この時点で{nm[tid]}の今季リーグ戦の1試合最多得点に並ぶ数字でした。")
        if gf == 0 and sum(1 for r in before if r["gf"] == 0) == 0:
            rec.append(f"{nm[tid]}が無得点で終わったのは、今季のリーグ戦で初めてでした。")
    return diff, rec
