"""終わった試合の振り返り欄に使う記録を、data/match_review.json に自動で残す（記録だけ。予想の計算はしない）。

・試合前：model.py が data/archive に予想を保存した回だけ、同じ時点の見どころ・順位・確率を写す。
　キックオフ後は model.py が予想を保存しないので、ここの記録もそれ以降は変わらない。
・試合後：結果が入った最初の更新で、試合後の順位・確率を1回だけ写す。
　結果を入力し直したときだけ、写し直す。
build.py の最初に呼ばれる。"""
import json
from datetime import datetime, timedelta, timezone

import highlights as _hl

JST = timezone(timedelta(hours=9))
SAME = ("p_home", "p_draw", "p_away", "score", "xg", "points", "rank", "top_scores")


def _at(D):
    """計算した時刻を日本時間で返す。generated_at は時差なしの表記（自動更新はUTC）なので、data_updated_at に近いほうで読む。"""
    g, u = datetime.fromisoformat(D["generated_at"]), datetime.fromisoformat(D["data_updated_at"])
    t = min((g.replace(tzinfo=z) for z in (timezone.utc, JST)), key=lambda x: abs(x - u))
    return t.astimezone(JST).replace(tzinfo=None).isoformat(timespec="minutes")


def _started(D, iso):
    """計算した時刻に、もう試合が始まっていたか。時刻未定（00:00）は、その日になったら始まったとみなす（model.py と同じ）。"""
    ko = datetime.fromisoformat(iso).astimezone(JST).replace(tzinfo=None)
    now = datetime.fromisoformat(_at(D))
    return now.date() >= ko.date() if (ko.hour, ko.minute) == (0, 0) else now >= ko


def _snap(D, tids):
    st = {x["id"]: x for x in D["standings"]}
    sim = D["simulation"]["teams"]
    return {"at": _at(D), "done": sum(1 for v in D["rounds"].values() for x in v if x["status"] == "FT"),
            **{t: {"rank": st[t]["rank"], "pts": st[t]["Pts"], "p_title": sim[t]["p_title"], "p_releg": sim[t]["p_releg"]} for t in tids}}


def update(rv, D, raw, results, archive):
    """rv を更新して返す。results = 過去の対戦もふくむ全結果（新しい順）。archive(id) = 保存済みの試合前の予想か None。"""
    gen = datetime.fromisoformat(D["generated_at"])
    for m in D["matches"]:
        a = archive(m["id"])
        # キックオフ前で、この回の計算で保存された予想だけを対象にする（時刻と中身の両方で確かめる）
        if _started(D, m["date"]) or not a or abs((gen - datetime.fromisoformat(a["made_at"])).total_seconds()) > 120 or any(a[k] != m[k] for k in SAME):
            continue
        g = [x for x in results if {x["home"], x["away"]} == {m["home"], m["away"]} and x["date"] < m["date"][:10]]
        rv[m["id"]] = {"highlights": _hl.highlights(m, D, raw, g), "before": _snap(D, (m["home"], m["away"]))}
    done = {x["id"]: x for v in D["rounds"].values() for x in v if x["status"] == "FT"}
    for i, r in rv.items():
        if "done" not in r["before"]:  # 手作業で写した第20節までの記録には触らない
            continue
        x = done.get(i)
        if not x:
            r.pop("after", None)
            r.pop("other_games", None)
        elif r.get("after", {}).get("result") != [x["hg"], x["ag"]]:
            r["after"] = {**_snap(D, (x["home"], x["away"])), "result": [x["hg"], x["ag"]]}
            r["other_games"] = r["after"]["done"] - r["before"]["done"] - 1
    return rv


def run(root, D, results):
    p = root / "data" / "match_review.json"
    rv = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    raw = json.loads((root / "data" / "raw.json").read_text(encoding="utf-8"))

    def archive(i):
        f = root / "data" / "archive" / f"{i}.json"
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
    update(rv, D, raw, results, archive)
    p.write_text(json.dumps(rv, ensure_ascii=False, indent=1), encoding="utf-8")
