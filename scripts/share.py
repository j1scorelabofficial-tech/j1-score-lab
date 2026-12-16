"""X（旧Twitter）投稿用の画像と投稿文を作る。

出力（dist/share/ ・検索には載せない）:
  index.html  … スマホで開いて「画像を保存 → 文をコピー → Xを開く」ができる投稿用ページ
  yosou.png   … 今節のスコア予想（1200×675）
  kekka.png   … 直近の節の答え合わせ（予想の記録がある節だけ）

画像はサイトと同じHTML＋CSSで描き、Chrome（ヘッドレス）で写真にする。
画像づくりに失敗してもサイトの更新は止めない（build.py から呼ぶときに例外を握る）。
"""
import html
import json
import re
import os
import shutil
import subprocess
import tempfile
import urllib.parse
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
OUT = DIST / "share"
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
D = json.loads((ROOT / "data" / "predictions.json").read_text(encoding="utf-8"))
T = D["teams"]
BASE = CFG["base_url"].rstrip("/")
WD = "月火水木金土日"
e = html.escape



def count_label(ms, rnd):
    """『全10試合』。前の節の延期分が混ざっていれば『全10試合＋第16節の延期分2試合』。"""
    main = sum(1 for m in ms if m.get("round", rnd) == rnd)
    other = {}
    for m in ms:
        if m.get("round", rnd) != rnd:
            other[m["round"]] = other.get(m["round"], 0) + 1
    extra = "".join(f"＋第{r}節の延期分{n}試合" for r, n in sorted(other.items()))
    return f"全{main}試合{extra}"

def col(tid):
    """カードの色帯：シャツの色（白・グレーに近いときはパンツの色）。"""
    c = T[tid]["colors"]
    h = c[0].lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    if abs(r - g) < 16 and abs(g - b) < 16 and r > 150:
        return c[1]
    if 0.299 * r + 0.587 * g + 0.114 * b < 70:  # 紺など暗い色は背景に沈むので、同じ色味のまま明るくする
        r, g, b = (int(v + (255 - v) * 0.45) for v in (r, g, b))
        return f"#{r:02X}{g:02X}{b:02X}"
    return c[0]


def day(iso):
    d = datetime.fromisoformat(iso)
    return f"{d.month}/{d.day}（{WD[d.weekday()]}）"


CSS = """
*{box-sizing:border-box;margin:0}
body{width:1200px;height:675px;overflow:hidden;background:#1D1240;color:#fff;
 font-family:'Noto Sans JP','Noto Sans CJK JP','Hiragino Sans',sans-serif;font-feature-settings:'palt'}
.card{position:relative;width:1200px;height:675px;padding:34px 48px 0;
 background:radial-gradient(900px 420px at 85% -10%,#3B2A8C 0%,rgba(59,42,140,0) 70%),#1D1240}
.top{display:flex;align-items:flex-end;justify-content:space-between;height:86px}
.brand{font-size:20px;font-weight:700;color:#CCFF4D;letter-spacing:.06em}
h1{font-size:44px;font-weight:700;line-height:1.15;margin-top:6px}
.meta{font-size:20px;color:#D3C9F7;text-align:right}
.meta b{font-size:34px;color:#CCFF4D;font-family:'Chakra Petch','Noto Sans JP',sans-serif}
.rows{margin-top:18px}
.row{display:grid;grid-template-columns:44px 1fr 150px 1fr 190px;align-items:center;height:46px;
 border-top:1px solid #44328A;font-size:25px;font-weight:700}
.rk{width:30px;height:30px;border-radius:7px;display:flex;align-items:center;justify-content:center;
 font-size:17px;font-family:'Chakra Petch',sans-serif;background:#3D2D7A;color:#D3C9F7;transform:skewX(-8deg)}
.rk.S{background:#CCFF4D;color:#141F00}.rk.A{background:#8B74F0;color:#fff}
.h,.a{display:flex;align-items:center;gap:12px;white-space:nowrap}
.h{justify-content:flex-end}
.bar{width:7px;height:28px;border-radius:2px}
.sc{text-align:center;font-family:'Chakra Petch','Noto Sans JP',sans-serif;font-size:32px;color:#CCFF4D;letter-spacing:.02em}
.sc small{display:block;font-size:13px;color:#D3C9F7;font-family:'Noto Sans JP',sans-serif;margin-top:-6px}
.pr{text-align:right;font-size:18px;color:#D3C9F7;font-weight:400}
.pr b{color:#fff;font-weight:700}
.ok{color:#CCFF4D}.ng{color:#FF8FAD}
.row.hit{background:rgba(204,255,77,.10);border-left:5px solid #CCFF4D;padding-right:4px}
.row.ex{background:rgba(204,255,77,.22);border-left:5px solid #CCFF4D;padding-right:4px}
.row.ex .sc,.row.hit .sc{color:#CCFF4D!important}
.row.miss{opacity:.55;font-weight:400}
.pr em{font-style:normal;font-size:15px;font-weight:700;background:#CCFF4D;color:#141F00;border-radius:6px;padding:2px 8px;margin-right:10px}
.pr em.w{background:transparent;color:#CCFF4D;border:1.5px solid #CCFF4D}
.hero{margin-top:14px;height:132px;border-radius:14px;padding:12px 20px;background:rgba(204,255,77,.10);border:2px solid #CCFF4D;
 display:grid;grid-template-columns:210px 1fr;column-gap:24px;align-items:center}
.hl{display:flex;flex-direction:column;justify-content:center;gap:6px;align-items:flex-start}
.hr{display:flex;flex-direction:column}
.hl b{font-size:22px;color:#CCFF4D}.hl span:not(.rk){font-size:16px;color:#D3C9F7}
.hl .rk{width:38px;height:38px;font-size:22px}
.hm{display:grid;grid-template-columns:1fr 170px 1fr;align-items:center;height:62px}
.bt{display:flex;align-items:center;gap:12px;font-size:34px;font-weight:700;color:#B9AEE6;white-space:nowrap}
.hm .bt:first-child{justify-content:flex-start;flex-direction:row-reverse}.bt.win{color:#fff}
.bs{text-align:center;font-family:'Chakra Petch',sans-serif;font-size:56px;font-weight:700;color:#CCFF4D;line-height:1}
.pb{display:flex;gap:3px;height:10px;margin-top:6px}.pb i{display:block;height:10px;border-radius:3px;background:#4A3A92}.pb i.on{background:#CCFF4D}
.pl{display:flex;justify-content:space-between;font-size:15px;color:#D3C9F7;margin-top:4px}
.rows{margin-top:10px}
.row.sm{height:38px;font-size:22px}.row.sm .sc{font-size:27px}.row.sm .pr{font-size:16px}.row.sm.xs{height:31px;font-size:19px}.row.sm.xs .sc{font-size:23px}.row.sm.xs .pr{font-size:14px}.pr small{font-size:12px;color:#CCFF4D;margin-right:2px}.hv{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:220px;display:block}
.dim{color:#9C90CF;font-weight:400}

.cc-top{display:flex;justify-content:space-between;align-items:center;height:56px}
.cc-tag{font-size:22px;font-weight:700;color:#141F00;background:#CCFF4D;border-radius:8px;padding:4px 14px}
.cc-title{margin-top:18px;font-size:60px;font-weight:700;line-height:1.25;max-height:150px;overflow:hidden}
.cc-key{margin-top:26px;background:rgba(255,255,255,.07);border-left:8px solid #CCFF4D;border-radius:10px;padding:16px 26px 18px}
.cc-key .lb{font-size:30px;font-weight:700;color:#fff;line-height:1.35}
.cc-key .nm{display:flex;align-items:baseline;gap:20px;margin-top:2px}
.cc-key .nm b{font-family:'Chakra Petch','Noto Sans JP',sans-serif;font-size:108px;line-height:1;color:#CCFF4D}
.cc-key .nm span{font-size:24px;color:#D3C9F7;line-height:1.4}
.cc-pts{margin-top:20px;font-size:27px;color:#fff;line-height:1.55}
.cc-pts div:before{content:'● ';color:#CCFF4D;font-size:20px}
.cc-notitle .cc-title{font-size:64px;max-height:none;margin-top:70px}
.foot{position:absolute;left:48px;right:48px;bottom:18px;display:flex;justify-content:space-between;font-size:18px;color:#D3C9F7}
.foot b{color:#fff}
"""


def page(body):
    return ("<!doctype html><html lang='ja'><head><meta charset='utf-8'>"
            "<link href='https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@400;700&family=Chakra+Petch:wght@600;700&display=swap' rel='stylesheet'>"
            f"<style>{CSS}</style></head><body><div class='card'>{body}</div></body></html>")


def pick(m):
    """予想した側とその確率の文。"""
    s = max((m["p_home"], "H"), (m["p_draw"], "D"), (m["p_away"], "A"))
    if s[1] == "D":
        return f"引分 <b>{round(s[0] * 100)}%</b>"
    t = T[m["home"] if s[1] == "H" else m["away"]]["short"]
    return f"{e(t)}勝ち <b>{round(s[0] * 100)}%</b>"


def team_cell(tid, cls):
    bar = f"<i class='bar' style='background:{col(tid)}'></i>"
    name = e(T[tid]["short"])
    return f"<div class='{cls}'>{name}{bar}</div>" if cls == "h" else f"<div class='{cls}'>{bar}{name}</div>"


def yosou_html(ms=None, heading=None, hero_label="今節の自信No.1"):
    """一番自信のある試合を上に大きく出し、残りは予想した勝ち側のチーム名を明るくして並べる。
    ms を渡すとその試合だけ（試合当日の投稿用）。並び順は predictions.json のまま（自信度の高い順）。"""
    whole = ms is None
    ms = D["matches"] if whole else ms
    first = min(m["date"] for m in ms)
    top, rest = ms[0], ms[1:]  # 延期分が混ざって11試合以上でも全部載せる
    side = max((top["p_home"], "H"), (top["p_draw"], "D"), (top["p_away"], "A"))[1]
    def big(tid, win):
        return f"<div class='bt {'win' if win else ''}'><i class='bar' style='background:{col(tid)}'></i>{e(T[tid]['short'])}</div>"
    ph, pd, pa = (round(top[k] * 100) for k in ("p_home", "p_draw", "p_away"))
    d = datetime.fromisoformat(top["date"])
    hero = (f"<div class='hero'><div class='hl'><span class='rk {top['rank']}'>{top['rank']}</span><b>{hero_label}</b>"
            f"<span class='hv'>{day(top['date'])} {d:%H:%M}{' ・ ' + e(top['venue'].split('（')[0]) if top.get('venue') else ''}</span></div>"
            f"<div class='hr'><div class='hm'>{big(top['home'], side == 'H')}<div class='bs'>{top['score'][0]}–{top['score'][1]}</div>{big(top['away'], side == 'A')}</div>"
            f"<div class='pb'><i style='width:{ph}%' class='{'on' if side == 'H' else ''}'></i><i style='width:{pd}%' class='{'on' if side == 'D' else ''}'></i><i style='width:{pa}%' class='{'on' if side == 'A' else ''}'></i></div>"
            f"<div class='pl'><span>{e(T[top['home']]['short'])}勝ち {ph}%</span><span>引き分け {pd}%</span><span>{e(T[top['away']]['short'])}勝ち {pa}%</span></div></div></div>")
    def row(m):
        sd = max((m["p_home"], "H"), (m["p_draw"], "D"), (m["p_away"], "A"))[1]
        hc = team_cell(m["home"], "h").replace("class='h'", f"class='h {'dim' if sd == 'A' else ''}'")
        ac = team_cell(m["away"], "a").replace("class='a'", f"class='a {'dim' if sd == 'H' else ''}'")
        late = f"<small>第{m['round']}節延期分・</small>" if m.get("round", D["round"]) != D["round"] else ""
        return (f"<div class='row sm{' xs' if len(rest) > 9 else ''}'><span class='rk {m['rank']}'>{m['rank']}</span>{hc}"
                f"<div class='sc'>{m['score'][0]}–{m['score'][1]}</div>{ac}<div class='pr'>{late}{pick(m)}</div></div>")
    rows = "".join(row(m) for m in rest)
    if rows.count("<div class='row sm") != len(ms) - 1:  # 1試合も落とさない
        raise RuntimeError("予想画像に載っていない試合があります")
    title = heading or f"J1 第{D['round']}節 スコア予想"
    meta = f"{day(first)}〜<br>{count_label(ms, D['round'])}" if whole else f"この日の<br>{len(ms)}試合"
    return page(f"<div class='top'><div><div class='brand'>J1スコア予想ラボ</div><h1>{e(title)}</h1></div>"
                f"<div class='meta'>{meta}</div></div>{hero}<div class='rows'>{rows}</div>"
                f"<div class='foot'><span>自信度の高い順 ・ 左がホーム ・ 明るい方が予想の勝ち</span><span>根拠データは <b>{e(BASE.split('//')[-1])}</b></span></div>")


def match_days():
    """今日以降で、試合のある日ごとの試合（自信度の高い順のまま）。日付は日本時間。"""
    from datetime import timezone, timedelta
    today = datetime.now(timezone(timedelta(hours=9))).date().isoformat()
    days = {}
    for m in D["matches"]:
        d = m["date"][:10]
        if d >= today and m.get("note") != "日程未定":  # 日程未定の試合は仮の日付なので、日ごとの投稿に入れない
            days.setdefault(d, []).append(m)
    return sorted(days.items())


def post_day(d, ms):
    top = ms[0]
    h, a = T[top["home"]]["short"], T[top["away"]]["short"]
    s = pick(top).replace("<b>", "").replace("</b>", "")
    lines = "".join(f"{T[m['home']]['short']} {m['score'][0]}-{m['score'][1]} {T[m['away']]['short']}\n" for m in ms[1:6])
    more = f"ほか{len(ms) - 6}試合\n" if len(ms) > 6 else ""
    body = (f"【今日のJ1 スコア予想】{day(ms[0]['date'])}\n"
            f"自信No.1：{h} {top['score'][0]}-{top['score'][1]} {a}（{s}）\n" + (f"\nほかの試合の予想\n{lines}" if lines else "") + f"{more}"
            f"確率と根拠はこちら\n{BASE}/")
    text = with_tags(body, ["Jリーグ", "J1", "サッカー", "WINNER"], club_tags(*[t for m in ms for t in (m["home"], m["away"])]))
    if xlen(text) > 280:  # 予想スコアの行を減らして必ず収める
        body = (f"【今日のJ1 スコア予想】{day(ms[0]['date'])}\n"
                f"自信No.1：{h} {top['score'][0]}-{top['score'][1]} {a}（{s}）\n"
                f"この日の{len(ms)}試合の予想はこちら\n{BASE}/")
        text = with_tags(body, ["Jリーグ", "J1", "サッカー", "WINNER"], club_tags(top["home"], top["away"]))
    return text


def kekka():
    """予想の記録がある最新の『終わった節』の答え合わせ。記録がなければ None。"""
    raw = json.loads((ROOT / "data" / "raw.json").read_text(encoding="utf-8"))
    logp = ROOT / "data" / "prediction_log.json"
    log = json.loads(logp.read_text(encoding="utf-8")) if logp.exists() else {}
    done = [f for f in raw["fixtures"] if f["status"] == "FT" and f["id"] in log]
    if not done:
        return None
    r = max(f["round"] for f in done)
    fs = sorted((f for f in done if f["round"] == r), key=lambda f: f["date"])
    out = []
    for f in fs:
        p = log[f["id"]]
        act = "H" if f["home_goals"] > f["away_goals"] else "D" if f["home_goals"] == f["away_goals"] else "A"
        out.append({"f": f, "p": p, "hit": p["side"] == act, "exact": list(p["score"]) == [f["home_goals"], f["away_goals"]]})
    return r, out


def kekka_html(r, out):
    """当たった試合を上に並べ、色で目立たせる（ぴったり → 勝敗的中 → はずれ の順）。"""
    hit = sum(x["hit"] for x in out)
    exact = sum(x["exact"] for x in out)
    order = sorted(out[:10], key=lambda x: (not x["exact"], not x["hit"], x["f"]["date"]))
    def row(x):
        cls = "row ex" if x["exact"] else "row hit" if x["hit"] else "row miss"
        mark = "◎" if x["exact"] else "○" if x["hit"] else "×"
        tag = "<em>ぴったり</em>" if x["exact"] else "<em class='w'>的中</em>" if x["hit"] else ""
        return (f"<div class='{cls}' style='grid-template-columns:44px 1fr 150px 1fr 190px'>"
                f"<span class='rk {'S' if x['hit'] else ''}'>{mark}</span>"
                f"{team_cell(x['f']['home_id'], 'h')}<div class='sc' style='color:#fff'>{x['f']['home_goals']}–{x['f']['away_goals']}</div>"
                f"{team_cell(x['f']['away_id'], 'a')}<div class='pr'>{tag}予想 <b class='{'ok' if x['hit'] else 'ng'}'>{x['p']['score'][0]}–{x['p']['score'][1]}</b></div></div>")
    rows = "".join(row(x) for x in order)
    return page(f"<div class='top'><div><div class='brand'>J1スコア予想ラボ</div><h1>J1 第{r}節 予想の答え合わせ</h1></div>"
                f"<div class='meta'>勝敗的中 <b>{hit}/{len(out)}</b><br>スコアぴったり {exact}試合</div></div><div class='rows'>{rows}</div>"
                f"<div class='foot'><span>◎ スコアぴったり ・ ○ 勝敗的中 ・ × はずれ</span><span>次節の予想は <b>{e(BASE.split('//')[-1])}</b></span></div>")


def ensure_font():
    """GitHub の実行環境に日本語フォントがなければ入れる（ない状態で撮ると文字が□になる）。"""
    try:
        has = subprocess.run(["fc-list", ":lang=ja"], capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:
        has = ""
    if not has and os.environ.get("GITHUB_ACTIONS"):
        subprocess.run("sudo apt-get update -qq && sudo apt-get install -y -qq fonts-noto-cjk", shell=True, timeout=300)


def shoot(doc, png):
    chrome = next((c for c in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser") if shutil.which(c)), None)
    if not chrome:
        raise RuntimeError("Chrome が見つからないので画像を作れません")
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "card.html"
        src.write_text(doc, encoding="utf-8")
        subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                        "--window-size=1200,675", "--virtual-time-budget=6000", f"--user-data-dir={tmp}/prof",
                        f"--screenshot={png}", src.as_uri()], capture_output=True, timeout=120, check=True)
    if not png.exists():
        raise RuntimeError("画像の書き出しに失敗しました")


TAG_FIX = {"横浜F・マリノス": "横浜Fマリノス", "京都サンガF.C.": "京都サンガ", "V・ファーレン長崎": "Vファーレン長崎"}


def xlen(text):
    """Xの文字数の数え方（日本語は2、URLは23）。上限は280。"""
    import re
    text = re.sub(r"https?://\S+", "x" * 23, text)
    return sum(1 if ord(c) < 0x1100 else 2 for c in text)


def with_tags(body, base, extra=()):
    """ハッシュタグを付ける。280を超えるならクラブ名のタグから削る。"""
    extra = list(extra)
    while True:
        text = body + "\n" + " ".join("#" + t for t in base + extra)
        if xlen(text) <= 280 or not extra:
            return text
        extra.pop()


def club_tags(*ids):
    return [TAG_FIX.get(T[i]["name"], T[i]["name"]).replace(" ", "") for i in ids if i in T]


def post_yosou():
    ms = D["matches"]
    top = ms[0]
    h, a = T[top["home"]]["short"], T[top["away"]]["short"]
    s = pick(top).replace("<b>", "").replace("</b>", "")
    return with_tags(f"【J1 第{D['round']}節 スコア予想】\n"
            f"今節の{top['rank']}ランク：{h} {top['score'][0]}-{top['score'][1]} {a}（{s}）\n"
            f"{count_label(ms, D['round'])}の予想と根拠データはこちら\n{BASE}/",
            ["Jリーグ", "J1", "サッカー", "toto", "toto予想", "WINNER"], club_tags(top["home"], top["away"]))


def post_kekka(r, out):
    """答え合わせの投稿文（画像と同じく ◎ぴったり → Sランク → ○的中 の順）。
    ◎とSランクの結果は必ず全部載せる。280字に収まらないときは
    ○の行を後ろから削る → 書き方を短くする、の順で縮める。最後に自己チェック。"""
    hit = sum(x["hit"] for x in out)
    exact = [x for x in out if x["exact"]]
    srank = [x for x in out if x["p"].get("rank") == "S" and not x["exact"]]
    opt = [x for x in out if x["hit"] and not x["exact"] and x not in srank]

    def sc(x):
        f = x["f"]
        return f"{T[f['home_id']]['short']} {f['home_goals']}-{f['away_goals']} {T[f['away_id']]['short']}"

    def ln(x, short):
        s_ = "（S）" if short else "（Sランク）"
        s_ = s_ if x["p"].get("rank") == "S" else ""
        if x["exact"]:
            return f"{'◎' if short else '◎スコアぴったり'}{s_}：{sc(x)}\n"
        if x["hit"]:
            return f"{'○' if short else '○的中'}{s_}：{sc(x)}\n"
        return f"×Sランクはずれ：{sc(x)}\n"

    ids = (exact[0]["f"]["home_id"], exact[0]["f"]["away_id"]) if exact else ()
    head = f"【J1 第{r}節 予想の答え合わせ】\n勝敗的中 {hit}/{len(out)}（{round(hit / len(out) * 100)}%）\n"
    tail = f"次節の予想はこちら\n{BASE}/"
    base = ["Jリーグ", "J1", "サッカー", "toto", "答え合わせ"]
    text = ""
    tiers = [(False, tail, base), (True, tail, base), (True, f"{BASE}/", ["Jリーグ", "J1", "toto"])]
    for short, tl, bs in tiers:
        for k in range(len(opt), -1, -1):
            more = "" if k == len(opt) else "ほかの的中は画像で\n"
            body = head + "".join(ln(x, short) for x in exact + srank + opt[:k]) + more + tl
            text = with_tags(body, bs, club_tags(*ids))
            if xlen(text) <= 280:
                check_kekka(text, r, out, sc)
                return text
    # それでも入らない（ぴったりが大量）ときは、ぴったりを件数でまとめる
    body = (head + f"◎スコアぴったり {len(exact)}試合（全部は画像で）\n"
            + "".join(ln(x, True) for x in out if x["p"].get("rank") == "S") + f"{BASE}/")
    text = with_tags(body, ["Jリーグ", "J1", "toto"])
    check_kekka(text, r, out, sc)
    return text


def check_kekka(text, r, out, sc):
    """投稿文の自己チェック。1つでもおかしければ止める（間違った投稿文は出さない）。"""
    hit = sum(x["hit"] for x in out)
    lines = text.splitlines()
    def line_of(x):
        return next((l for l in lines if l.endswith("：" + sc(x))), None)
    errs = []
    if xlen(text) > 280:
        errs.append(f"280字オーバー（{xlen(text)}）")
    if f"勝敗的中 {hit}/{len(out)}（" not in text:
        errs.append("的中数が合わない")
    n_ex = sum(x["exact"] for x in out)
    summary = f"◎スコアぴったり {n_ex}試合（全部は画像で）" in lines
    for x in out:
        l = line_of(x)
        if x["exact"] and not summary and not (l and l.startswith("◎")):
            errs.append(f"ぴったりが抜けている：{sc(x)}")
        if x["p"].get("rank") == "S" and not l:
            errs.append(f"Sランクの結果が抜けている：{sc(x)}")
        if l and l.startswith(("◎", "○")) and not x["hit"]:
            errs.append(f"はずれを当たりと書いている：{sc(x)}")
        if l and l.startswith("◎") and not x["exact"]:
            errs.append(f"ぴったりでないのに◎：{sc(x)}")
    if not summary and sum(l.startswith("◎") for l in lines) != n_ex:
        errs.append("◎の数がぴったりの数と合わない")
    if errs:
        raise RuntimeError(f"第{r}節の答え合わせ投稿文チェックNG：" + " / ".join(errs) + "\n" + text)


def latest_columns():
    """公開から14日以内のコラム（新しい順、最大3本）の投稿文。記事の頭に x_tags: を書けばそのタグも付く。"""
    from datetime import date
    found = []
    for f in sorted((ROOT / "data" / "columns").glob("*.md")):
        head = {}
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip() == "---":
                break
            if ":" in line:
                k, v = line.split(":", 1)
                head[k.strip()] = v.strip()
        if head.get("draft") or not head.get("slug") or not head.get("date"):
            continue
        if (date.today() - date.fromisoformat(head["date"])).days <= 14:
            found.append((head["date"], f.name, head))
    out = []
    for _, _, h in sorted(found, reverse=True)[:3]:
        tags = ["Jリーグ", "J1", "サッカー", "コラム"] + h.get("x_tags", "").replace("#", "").split()
        out.append((h, with_tags(f"【コラム更新】\n{h['title']}\n{BASE}/column/{h['slug']}", tags)))
    return out


def column_card_html(h):
    """コラム1本の画像（1200×675）。記事の頭に card_num / card_label / card_points（｜区切り）を書くと大きく出す。"""
    num, label = h.get("card_num", ""), h.get("card_label", "")
    note = ""
    m = re.match(r"^(.*?)（(.*)）$", label)
    if m:  # 「ラベル（補足）」は、ラベルを上に、補足を数字の横に小さく出す
        label, note = m.group(1), m.group(2)
    pts = [x.strip() for x in h.get("card_points", "").split("｜") if x.strip()][:3]
    head = h.get("card_title") or h["title"].split("　")[0]  # 画像では短い見出しだけを大きく出す
    key = (f"<div class='cc-key'><div class='lb'>{e(label)}</div>"
           f"<div class='nm'><b>{e(num)}</b>{f'<span>{e(note)}</span>' if note else ''}</div></div>") if num else ""
    body = (f"<div class='{'' if num else 'cc-notitle'}'><div class='cc-top'><span class='brand'>J1スコア予想ラボ ・ コラム</span>"
            f"<span class='cc-tag'>{e(h.get('tag', 'コラム'))}</span></div>"
            f"<div class='cc-title'>{e(head)}</div>{key}"
            f"<div class='cc-pts'>{''.join(f'<div>{e(x)}</div>' for x in pts)}</div></div>"
            f"<div class='foot'><span>続きはサイトで</span><b>j1-score-lab.pages.dev/column/{e(h['slug'])}</b></div>")
    return page(body)


def posted_keys():
    """data/input/posted.txt に書いた「Xに投稿済み」の記号。"""
    f = ROOT / "data" / "input" / "posted.txt"
    if not f.exists():
        return set()
    return {ln.split("#", 1)[0].strip() for ln in f.read_text(encoding="utf-8").splitlines()} - {""}


def share_page(items):
    blocks = ""
    done = posted_keys()
    n_todo = sum(1 for it in items if it[2] and it[4] not in done)
    for i, (title, img, text, when, key) in enumerate(items):
        if not text:
            blocks += f'<section class="panel" style="border:2px solid #ff5c5c"><h2>{e(title)}</h2><p class="lead">{e(when)}</p></section>'
            continue
        intent = "https://x.com/intent/post?text=" + urllib.parse.quote(text)
        on = key in done
        badge = (f'<label class="pchk{" on" if on else ""}" data-key="{e(key)}" data-fixed="{1 if on else 0}">'
                 f'<input type="checkbox"{" checked disabled" if on else ""}> <span>{"投稿済み（Xで確認）" if on else "投稿した"}</span></label>')
        blocks += f"""<section class="panel pitem{" done" if on else ""}" data-key="{e(key)}"><div class="phead"><h2>{e(title)}</h2>{badge}</div>
<p class="lead">{e(when)} <small class="pkey">記号 {e(key)}</small></p>
<div class="pbody">
{f'''<img src="{img}?v={D['round']}-{datetime.now():%m%d%H%M}" alt="{e(title)}" style="width:100%;border-radius:10px;display:block">
<p class="lead" style="margin-top:8px">① 画像を長押し →「"写真"に保存」</p>''' if img else '<p class="lead" style="margin-top:8px">① 画像は不要です（URLを入れると記事のカードが自動で付きます）</p>'}
<textarea id="t{i}" readonly style="width:100%;height:150px;margin-top:4px;border-radius:10px;border:1px solid #5B45AD;background:#1D1240;color:#fff;padding:10px;font:inherit;font-size:13px">{e(text)}</textarea>
<div style="display:flex;gap:10px;margin-top:8px"><button class="btn ghost" style="flex:1;margin:0" onclick="navigator.clipboard.writeText(document.getElementById('t{i}').value);this.textContent='コピーしました'">② 文をコピー</button>
<a class="btn" style="flex:1;margin:0" href="{intent}">③ Xで投稿する</a></div>
<p class="lead" style="margin-top:8px">{"③で開く画面には文が入っています。写真アイコンから①の画像を付けて投稿してください。" if img else "③で開く画面には文が入っています。そのまま投稿してください。"}</p></div></section>"""
    if not items:
        blocks = '<section class="panel"><p>まだ投稿できるものがありません。</p></section>'
    doc = f"""<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>運営者ページ｜{e(CFG['site_name'])}</title>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@400;700&family=Chakra+Petch:wght@600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="../assets/style.css"></head><body><div class="wrap">
<div class="about-hero"><h1>運営者ページ</h1><p>運営者用。検索には出ません。毎朝の更新で中身が新しくなります。</p></div>
<section class="panel"><h2>よく使うリンク</h2>
<a class="btn" style="margin:8px 0 0" href="https://claude.ai/artifact/FA9Kv2vZHWVPMYKxGLvTib">手順書を開く</a>
<a class="btn ghost" style="margin:8px 0 0" href="https://github.com/j1scorelabofficial-tech/j1-score-lab/edit/main/data/input/results.txt">結果を入力する（results.txt）</a>
<a class="btn ghost" style="margin:8px 0 0" href="https://github.com/j1scorelabofficial-tech/j1-score-lab/actions/workflows/daily.yml">今すぐ更新する（Run workflow）</a>
<a class="btn ghost" style="margin:8px 0 0" href="../index.html">サイトを見る</a></section>
<div class="list-head"><div><h1>X投稿</h1></div></div>
<p class="lead" id="psum" style="margin:0 4px 10px">まだ投稿していないもの：<b>{n_todo}件</b>。投稿したら右上の「投稿した」にチェック（このスマホに記録されます）。Claude がXを確認して「投稿済み」に確定させます。</p>
<style>
.phead{{display:flex;justify-content:space-between;align-items:flex-start;gap:10px}}.phead h2{{margin:0}}
.pchk{{flex:none;display:inline-flex;align-items:center;gap:6px;font-size:13px;font-weight:700;padding:6px 10px;border-radius:999px;border:1px solid #5B45AD;background:#1D1240;color:#fff;cursor:pointer;white-space:nowrap}}
.pchk input{{width:18px;height:18px;accent-color:#C8F560;margin:0}}
.pchk.on{{background:#C8F560;color:#1D1240;border-color:#C8F560}}
.pkey{{opacity:.6;font-size:11px;margin-left:4px}}
.pitem.done .pbody{{display:none}}.pitem.done{{opacity:.75}}
.pitem.done .pshow{{display:inline-block}}.pshow{{display:none;margin-top:6px;font-size:13px;color:var(--acc);background:none;border:0;padding:0;text-decoration:underline}}
</style>{blocks}
<script>
(function(){{
  var K="j1lab-posted", s={{}};
  try{{ s=JSON.parse(localStorage.getItem(K)||"{{}}")||{{}}; }}catch(e){{}}
  function save(){{ try{{ localStorage.setItem(K, JSON.stringify(s)); }}catch(e){{}} }}
  function paint(){{
    var todo=0;
    document.querySelectorAll(".pitem").forEach(function(sec){{
      var lab=sec.querySelector(".pchk"), fixed=lab.getAttribute("data-fixed")==="1", k=lab.getAttribute("data-key");
      var on=fixed||!!s[k];
      sec.classList.toggle("done",on); lab.classList.toggle("on",on);
      lab.querySelector("input").checked=on;
      if(!fixed) lab.querySelector("span").textContent=on?"投稿した ✓":"投稿した";
      if(!on) todo++;
      if(!sec.querySelector(".pshow")){{
        var b=document.createElement("button"); b.className="pshow"; b.type="button"; b.textContent="中身を表示";
        b.onclick=function(){{ var pb=sec.querySelector(".pbody"); pb.style.display=pb.style.display==="block"?"":"block"; }};
        sec.querySelector(".lead").after(b);
      }}
    }});
    var el=document.querySelector("#psum b"); if(el) el.textContent=todo+"件";
  }}
  document.querySelectorAll(".pchk").forEach(function(lab){{
    if(lab.getAttribute("data-fixed")==="1") return;
    lab.querySelector("input").addEventListener("change",function(ev){{
      var k=lab.getAttribute("data-key"); if(ev.target.checked) s[k]=Date.now(); else delete s[k]; save(); paint();
    }});
  }});
  paint();
}})();
</script></div></body></html>"""
    (OUT / "index.html").write_text(doc, encoding="utf-8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ensure_font()
    items = []
    shoot(yosou_html(), OUT / "yosou.png")
    try:  # SNSのリンクカード用（/share/ は検索エンジン向けに止めているので、トップ直下にも置く）
        import shutil
        shutil.copy(OUT / "yosou.png", DIST / "og.png")
    except Exception as ex:
        print(f"og.png のコピーに失敗: {ex}")
    first = min(m["date"] for m in D["matches"])
    items.append((f"第{D['round']}節の予想", "yosou.png", post_yosou(), f"おすすめ：{day(first)}の前日か当日の朝に投稿", f"yosou-{D['round']}"))
    days = match_days()
    if len(days) > 1:  # 2日以上に分かれている節だけ、日ごとの投稿を出す
        for d, ms in days:
            fn = f"day-{d}.png"
            shoot(yosou_html(ms, f"J1 第{D['round']}節 {day(ms[0]['date'])}の試合", "この日の自信No.1"), OUT / fn)
            items.append((f"{day(ms[0]['date'])}の試合（当日の朝に）", fn, post_day(d, ms), f"おすすめ：{day(ms[0]['date'])}の朝に投稿", f"day-{d}"))
    k = kekka()
    if k:
        shoot(kekka_html(*k), OUT / "kekka.png")
        try:
            items.append((f"第{k[0]}節の答え合わせ", "kekka.png", post_kekka(*k), "おすすめ：結果を入力した翌朝に投稿", f"kekka-{k[0]}"))
        except RuntimeError as ex:  # 自己チェックNG：投稿ボタンを出さず、はっきり止める
            print(ex)
            items.append((f"⚠ 第{k[0]}節の答え合わせ（まだ投稿しないで）", "", "",
                          "自動チェックで投稿文におかしな点が見つかりました。Claude に「答え合わせのチェックNG」と伝えてください。", ""))
    import columns as _cols
    imgdir = DIST / "column" / "img"
    imgdir.mkdir(parents=True, exist_ok=True)
    for a in _cols.load(ROOT):
        try:
            shoot(column_card_html(a), imgdir / f"{a['slug']}.png")
        except Exception as ex:
            print(f"コラム画像を作れませんでした {a['slug']}: {ex}")
    for a in _cols.load(ROOT):  # 運営者のひとことが無いコラムは、はっきり知らせる（入れ忘れ防止）
        if not a.get("comment"):
            print(f"⚠ 運営者のひとことが未記入: {a['slug']}")
            items.insert(0, (f"⚠ コラム「{a['title'][:20]}…」に運営者のひとことがありません", "", "",
                             "Claude に「ひとこと未記入」と伝えてください。質問に答えてもらって追記します。", ""))
    for h, text in latest_columns():
        img = f"../column/img/{h['slug']}.png" if (imgdir / f"{h['slug']}.png").exists() else ""
        items.append((f"コラム「{h['title'][:24]}…」", img, text, f"公開日 {h['date']}。1日1本ずつ投稿するのがおすすめ", f"column-{h['slug']}"))
    share_page(items)
    print(f"share: {', '.join(i[0] for i in items)}")


if __name__ == "__main__":
    main()
