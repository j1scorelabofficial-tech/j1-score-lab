"""検証：シュート数（Football LAB）を予想に混ぜると当たるようになるか。

data/stats/fl_matches.csv だけで完結する（スコアもこのファイルに入っている）。
結果は data/stats/fl_result.txt に書く。予想・サイトには一切影響しない。
"""
import csv
import math
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "stats" / "fl_matches.csv"
OUT = ROOT / "data" / "stats" / "fl_result.txt"
NAME = {"鹿島": "kasm", "水戸": "mito", "浦和": "uraw", "千葉": "chib", "柏": "kasw", "FC東京": "fctk", "東京Ｖ": "tk-v",
        "町田": "mcd", "川崎Ｆ": "ka-f", "横浜FM": "y-fm", "清水": "shim", "名古屋": "nago", "京都": "kyot", "Ｇ大阪": "g-os",
        "Ｃ大阪": "c-os", "神戸": "kobe", "岡山": "okay", "広島": "hiro", "福岡": "fuku", "長崎": "ngsk", "横浜FC": "y-fc",
        "湘南": "shon", "新潟": "niig", "磐田": "iwat", "札幌": "sapp", "鳥栖": "tosu"}
SW = {"2024": 0.75, "2025": 0.75, "sp": 1.0}  # 今季以外の重み（本番モデルと同じ）
HL, SHRINK, RHO = 60, 9, 0.05


def day(season, md):
    m, d = (int(x) for x in md.split("."))
    y = {"2024": 2024, "2025": 2025, "sp": 2026}.get(season) or (2026 if m >= 7 else 2027)
    return date(y, m, d).toordinal()


def num(s):
    try:
        return float(str(s).rstrip("%"))
    except ValueError:
        return None


def load():
    rows = [r for r in csv.DictReader(open(SRC, encoding="utf-8")) if r["相手"] in NAME]
    idx = {(r["シーズン"], r["チーム"], r["節"], NAME[r["相手"]]): r for r in rows}
    ms = []
    for r in rows:
        if r["HA"] != "H":
            continue
        a = NAME[r["相手"]]
        o = idx.get((r["シーズン"], a, r["節"], r["チーム"]))
        hg, ag = (int(x) for x in r["スコア"].split("-"))
        ms.append(dict(season=r["シーズン"], round=int(r["節"]), day=day(r["シーズン"], r["開催日"]), h=r["チーム"], a=a,
                       hg=hg, ag=ag, hs=num(r["シュート"]), as_=num(o["シュート"]) if o else None,
                       hk=num(r["KAGI"]), ak=num(o["KAGI"]) if o else None))
    return sorted(ms, key=lambda m: m["day"])


def pois(k, lam):
    return math.exp(-lam) * lam ** k / math.factorial(k)


def ratings(ws, fh, fa):
    """重み付きで、チームごとの「作った量 / 許した量」を平均比で出す（試合が少ないほど平均に寄せる）。"""
    ws = [(m, k) for m, k in ws if m[fh] is not None and m[fa] is not None]
    tw = sum(k for _, k in ws)
    if not tw:
        return {}, 1
    avg = sum(k * (m[fh] + m[fa]) for m, k in ws) / (2 * tw)
    acc = defaultdict(lambda: [0.0, 0.0, 0.0])
    for m, k in ws:
        acc[m["h"]][0] += k * m[fh]; acc[m["h"]][1] += k * m[fa]; acc[m["h"]][2] += k
        acc[m["a"]][0] += k * m[fa]; acc[m["a"]][1] += k * m[fh]; acc[m["a"]][2] += k
    out = {t: ((f + SHRINK * avg) / ((n + SHRINK) * avg), (g + SHRINK * avg) / ((n + SHRINK) * avg))
           for t, (f, g, n) in acc.items()}
    return out, avg


def evaluate(ms, w_shot, w_kagi, tests):
    res = {}
    for s, rmin in tests:
        ll = acc = ex = n = 0
        cur = [m for m in ms if m["season"] == s]
        for r in sorted({m["round"] for m in cur}):
            if r < rmin:
                continue
            T = [m for m in cur if m["round"] == r]
            d0 = min(m["day"] for m in T)
            ws = []
            for m in ms:
                if m["day"] >= d0:
                    continue
                k = 0.5 ** ((d0 - m["day"]) / 7 / HL) * (1.0 if m["season"] == s else SW.get(m["season"], 0))
                if k > 1e-6:
                    ws.append((m, k))
            if not ws:
                continue
            tw = sum(k for _, k in ws)
            ah = sum(k * m["hg"] for m, k in ws) / tw
            aa = sum(k * m["ag"] for m, k in ws) / tw
            G, _ = ratings(ws, "hg", "ag")
            S, _ = ratings(ws, "hs", "as_")
            K, _ = ratings(ws, "hk", "ak")
            for m in T:
                def att_def(t):
                    g = G.get(t, (1, 1)); sh = S.get(t, g); kg = K.get(t, g)
                    wg = 1 - w_shot - w_kagi
                    return (g[0] ** wg * sh[0] ** w_shot * kg[0] ** w_kagi,
                            g[1] ** wg * sh[1] ** w_shot * kg[1] ** w_kagi)
                (a1, d1), (a2, d2) = att_def(m["h"]), att_def(m["a"])
                lh, la = ah * a1 * d2, aa * a2 * d1
                g = [[pois(i, lh) * pois(j, la) for j in range(8)] for i in range(8)]
                g[0][0] *= 1 - lh * la * RHO; g[0][1] *= 1 + lh * RHO; g[1][0] *= 1 + la * RHO; g[1][1] *= 1 - RHO
                t = sum(map(sum, g))
                g = [[x / t for x in row] for row in g]
                p = {"H": sum(g[i][j] for i in range(8) for j in range(i)),
                     "D": sum(g[i][i] for i in range(8))}
                p["A"] = 1 - p["H"] - p["D"]
                act = "H" if m["hg"] > m["ag"] else "D" if m["hg"] == m["ag"] else "A"
                side = max(p, key=p.get)
                ok = {"H": lambda i, j: i > j, "D": lambda i, j: i == j, "A": lambda i, j: i < j}[side]
                b = max((g[i][j], i, j) for i in range(8) for j in range(8) if ok(i, j))
                ll += -math.log(max(p[act], 1e-9)); acc += side == act; ex += (b[1], b[2]) == (m["hg"], m["ag"]); n += 1
        res[s] = (n, acc, ex, ll)
    return res


def fmt(res):
    n = sum(v[0] for v in res.values())
    a = sum(v[1] for v in res.values()); e = sum(v[2] for v in res.values()); l = sum(v[3] for v in res.values())
    by = " ".join(f"{s}:{v[1] / v[0] * 100:.1f}%({v[0]})" for s, v in res.items() if v[0])
    return f"勝敗{a / n * 100:.1f}% ぴったり{e / n * 100:.1f}% 対数損失{l / n:.4f} 試合{n} | {by}"


def main():
    ms = load()
    miss = sum(m["as_"] is None for m in ms)
    tests = [("2025", 1), ("sp", 1), ("2026", 1)]
    lines = [f"試合数 {len(ms)}（相手のシュートが見つからない {miss}）",
             "シーズン別: " + " ".join(f"{s}={sum(m['season'] == s for m in ms)}" for s in ("2024", "2025", "sp", "2026"))]
    for ws, wk in [(0, 0), (0.25, 0), (0.5, 0), (0.75, 0), (1.0, 0), (0, 0.25), (0, 0.5), (0.25, 0.25), (0.5, 0.25)]:
        lines.append(f"シュート{ws:.2f} KAGI{wk:.2f}: " + fmt(evaluate(ms, ws, wk, tests)))
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
