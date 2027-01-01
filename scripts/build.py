"""data/predictions.json から、公開用のページ一式を dist/ に書き出す。

ページは事前に HTML として作る（静的サイト）。検索エンジンが中身を読みやすく、表示も速い。
使い方: python scripts/build.py
"""
import html
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
D = json.loads((ROOT / "data" / "predictions.json").read_text(encoding="utf-8"))
T = D["teams"]
SITE = CFG["site_name"]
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

def upd_short():
    d = datetime.fromisoformat(D["data_updated_at"])
    return f"{d.month}/{d.day} {d.hour}:{d.minute:02d}"


def dt(iso, with_time=True):
    d = datetime.fromisoformat(iso)
    s = f"{d.month}/{d.day}（{WD[d.weekday()]}）"
    if not with_time:
        return s
    if d.hour == 0 and d.minute == 0:  # 0:00 は「キックオフ時刻がまだ発表されていない」の印
        return s + " 時刻未定"
    return s + f" {d.hour}:{d.minute:02d}"


def tbd(m):
    return m.get("note") == "日程未定"


def when(m, with_time=True, short=True):
    """試合の日時。日程未定・候補日つき（schedule.csv の備考）も正しく見せる。short は一覧用の短い表記。"""
    if tbd(m):
        return "日程未定"
    s = dt(m["date"], with_time)
    note = m.get("note") or ""
    if not note:
        return s
    if short:
        return s + "（仮）" if "または" in note else s
    return s + f"（{note}）"


def venue(m):
    return m.get("venue") or T[m["home"]]["stadium"]


def pct(x):
    return f"{round(x * 100)}%"


def kit(tid):
    return f'<span class="kit" aria-hidden="true"><i style="background:{tcol(tid)}"></i></span>'


NAV_JS = """<script>(function(){var n=document.querySelector('.nav');if(!n)return;var a=n.querySelector('[aria-current]');if(a){n.scrollLeft=(a.getBoundingClientRect().left-n.getBoundingClientRect().left)-(n.clientWidth-a.offsetWidth)/2;}function f(){n.classList.toggle('at-end',n.scrollLeft+n.clientWidth>=n.scrollWidth-4);}n.addEventListener('scroll',f,{passive:true});f();})();</script>"""  # メニューの今いるページを中央に寄せ、右端まで来たらフェードを消す


def clean_url(path):
    """Cloudflare Pages は .html を外したURLに転送するので、正式なURLも .html なしにそろえる。"""
    if path.endswith("index.html"):
        return path[:-len("index.html")]
    return path[:-5] if path.endswith(".html") else path


def clean_links():
    """サイト内リンクの .html を外す（転送をはさまず正式なURLへ直接つなぐ）。書き出しの最後に1回だけ行う。"""
    def fix(m):
        p, sep, anchor = m.group(1).partition("#")
        return f'href="{clean_url(p) or "./"}{sep}{anchor}"'
    n = 0
    for f in DIST.rglob("*.html"):
        doc = f.read_text(encoding="utf-8")
        new, k = re.subn(r'href="((?!https?:)[^":?]*\.html(?:#[^"]*)?)"', fix, doc)
        if k:
            f.write_text(new, encoding="utf-8")
            n += k
    print(f"clean links: {n}")


def build_404():
    """存在しないURL用のページ。どの階層のURLでも崩れないよう、リンクとCSSは「/」から始まる絶対パスにする。サイトマップには載せない。"""
    page("404.html", f"ページが見つかりません｜{SITE}", "お探しのページは見つかりませんでした。",
         """<div class="about-hero"><h1>ページが見つかりません</h1><p>URLが間違っているか、ページが移動・削除された可能性があります。お手数ですが、下のリンクからお探しください。</p></div>
<section class="panel"><a class="btn" style="margin-top:0" href="index.html">今節のスコア予想（トップページ）<span aria-hidden="true">→</span></a>
<a class="btn ghost" href="season.html">順位予想（優勝・降格の確率）</a></section>""")
    f = DIST / "404.html"
    doc = f.read_text(encoding="utf-8")
    doc = re.sub(r'<link rel="canonical"[^>]*>', '<meta name="robots" content="noindex">', doc)
    doc = re.sub(r'<meta property="og:url"[^>]*>\n|<script type="application/ld\+json">.*?</script>\n?', "", doc)
    doc = re.sub(r'(href|src)="(?!https?:|/|#|mailto:|data:)([^"]*)"', lambda m: f'{m.group(1)}="/{clean_url(m.group(2))}"', doc)
    f.write_text(doc, encoding="utf-8")


def breadcrumb(path, title):
    """検索結果に「ホーム › 順位表 › チーム名」のような道筋を出すための構造化データ。"""
    if path == "index.html":
        return None
    base = CFG["base_url"].rstrip("/")
    items = [("ホーム", base + "/")]
    parent = {"match": ("日程・結果", "results.html"), "team": ("順位表", "standings.html"), "column": ("コラム", "column/index.html")}.get(path.split("/")[0]) if "/" in path else None
    if parent and path != parent[1]:
        items.append((parent[0], base + "/" + clean_url(parent[1])))
    items.append((title.split("｜")[0], base + "/" + clean_url(path)))
    return {"@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [{"@type": "ListItem", "position": i, "name": n, "item": u} for i, (n, u) in enumerate(items, 1)]}


def page(path, title, desc, body, nav="", jsonld=None, og=None):
    depth = path.count("/")
    up = "../" * depth
    canonical = CFG["base_url"].rstrip("/") + "/" + clean_url(path)
    navs = [("index.html", "今節の予想", "top"), ("toto.html", "toto予想", "toto"), ("standings.html", "順位表", "standings"), ("season.html", "順位予想", "season"),
            ("results.html", "日程・結果", "results"), ("ranking.html", "データランキング", "ranking"), ("column/index.html", "コラム", "column")]
    navhtml = "".join(f'<a href="{up}{h}"{" aria-current=\"page\"" if k == nav else ""}>{t}</a>' for h, t, k in navs)
    ld = f'<script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False)}</script>' if jsonld else ""
    bc = breadcrumb(path, title)
    if bc and "BreadcrumbList" not in ld:
        ld += f'\n<script type="application/ld+json">{json.dumps(bc, ensure_ascii=False)}</script>'
    note = ""
    back_js = "if(document.referrer&&new URL(document.referrer).origin===location.origin&&history.length>1){history.back();return false}"
    is_top = path == "index.html"
    backbar = "" if is_top else f'<a class="backbar" href="{up}index.html" onclick="{back_js}"><span aria-hidden="true">‹</span>戻る</a>'
    hdrback = "" if is_top else f'<a class="hdr-back" href="{up}index.html" onclick="{back_js}" aria-label="前のページに戻る">‹</a>'
    backbottom = "" if is_top else f'<div style="padding:20px 16px 0;display:flex;gap:10px"><a class="btn ghost" href="{up}index.html" onclick="{back_js}" style="flex:1;margin:0">‹ 前のページへ</a><a class="btn ghost" href="{up}index.html" style="flex:1;margin:0">トップへ</a></div>'
    gsv = f'<meta name="google-site-verification" content="{e(CFG["google_site_verification"])}">' if CFG.get("google_site_verification") else ""
    doc = f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{canonical}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:type" content="{'article' if path.startswith('column/') and not path.endswith('index.html') else 'website'}">
<meta property="og:url" content="{canonical}">
<meta property="og:locale" content="ja_JP">
<meta property="og:site_name" content="{SITE}">
<meta property="og:image" content="{og or (CFG["base_url"].rstrip("/") + "/og.png?v=" + str(D['round']))}">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#1D1240">
<link rel="icon" href="{up}favicon.ico" sizes="48x48">
<link rel="icon" href="{up}favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="{up}apple-touch-icon.png">
{gsv}
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Chakra+Petch:wght@600;700&display=swap" rel="stylesheet" media="print" onload="this.media='all'">
<noscript><link href="https://fonts.googleapis.com/css2?family=Chakra+Petch:wght@600;700&display=swap" rel="stylesheet"></noscript>
<link rel="stylesheet" href="{up}assets/style.css">
{ld}
</head>
<body>
<div class="wrap">
<header class="hdr">
{hdrback}<a class="logo" href="{up}index.html"><svg width="24" height="24" viewBox="0 0 22 22" aria-hidden="true"><rect x="1" y="1" width="20" height="20" rx="5" fill="#3B2A8C"/><path d="M6 15l4-8 3 5 3-3" stroke="#C6FF3D" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>{SITE}</a>
<span class="round">J1 第{D['round']}節<small>{upd_short()} 更新</small></span>
</header>
<div class="nav-wrap"><nav class="nav" aria-label="メインメニュー">{navhtml}</nav><span class="nav-more" aria-hidden="true">›</span></div>
{NAV_JS}
{note}
{body}
{backbottom}
<footer class="foot">
<p>データは毎朝6時に自動更新 ・ 最終更新 {dt(D['data_updated_at'])}</p>
<p>予想は統計モデルによる確率で、結果を保証するものではありません。<a href="{up}about.html">予想の仕組み</a></p>
<p class="foot-links"><a href="{up}accuracy.html">的中率の推移</a><a href="{up}operator.html">運営者情報</a><a href="{up}privacy.html">プライバシーポリシー</a><a href="{up}contact.html">お問い合わせ</a></p>
<p>© {SITE}</p>
</footer>
</div>
</body>
</html>
"""
    out = DIST / path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(doc, encoding="utf-8")
    return path


def tcol(tid):
    """背景に沈まない表示用のチームカラー。暗い色は別の色に替えず、同じ色を明るくして使う。"""
    def lum(rgb):
        f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
        r, g, b = (x / 255 for x in rgb)
        return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)
    hx = T[tid]["colors"][0]
    rgb = [int(hx[i:i + 2], 16) for i in (1, 3, 5)]
    if max(rgb) - min(rgb) < 24:  # 黒や灰色はクラブらしさが出ないので2色目を使う
        hx2 = T[tid]["colors"][1]
        rgb2 = [int(hx2[i:i + 2], 16) for i in (1, 3, 5)]
        if max(rgb2) - min(rgb2) >= 24:
            rgb = rgb2
    t = 0.0
    while lum([round(c + (255 - c) * t) for c in rgb]) < 0.12 and t < 0.9:
        t += 0.05
    return "#" + "".join(f"{round(c + (255 - c) * t):02X}" for c in rgb)


def nfs(name):
    """チーム名が1行に収まるよう、長さに応じて文字サイズを決める。"""
    n = len(name)
    return 15 if n <= 7 else 13 if n <= 8 else 12 if n <= 9 else 11


def probbar(m):
    return (f'<div class="probbar" role="img" aria-label="勝ち{pct(m["p_home"])} 引き分け{pct(m["p_draw"])} 負け{pct(m["p_away"])}">'
            f'<i style="width:{m["p_home"]*100:.1f}%;background:{tcol(m["home"])}"></i><i style="width:{m["p_draw"]*100:.1f}%;background:var(--mid)"></i>'
            f'<i style="width:{m["p_away"]*100:.1f}%;background:{tcol(m["away"])}"></i></div>')


def versus(m, up="", mark_win=False):
    h, a = T[m["home"]], T[m["away"]]
    sd = side_of(m) if mark_win else ""
    wh, wa = (" win" if sd == "H" else ""), (" win" if sd == "A" else "")
    return f"""<div class="versus">
<a class="team{wh}" href="{up}team/{h['id']}.html" style="--tc:{tcol(h['id'])}"><div class="name" style="font-size:{nfs(h['name'])}px">{e(h['name'])}</div><div class="meta">ホーム ・ {h['rank']}位</div></a>
<p class="n big-score">{m['score'][0]}<span>–</span>{m['score'][1]}</p>
<a class="team{wa}" href="{up}team/{a['id']}.html" style="--tc:{tcol(a['id'])}"><div class="name" style="font-size:{nfs(a['name'])}px">{e(a['name'])}</div><div class="meta">アウェイ ・ {a['rank']}位</div></a>
</div>
{probbar(m)}
<div class="problabels"><span>{e(h['short'])}の勝ち <b class="n">{pct(m['p_home'])}</b></span><span>引き分け <b class="n">{pct(m['p_draw'])}</b></span><span>{e(a['short'])}の勝ち <b class="n">{pct(m['p_away'])}</b></span></div>"""


def chips(m):
    if not m["buffs"]:
        return ""
    return '<div class="chips">' + "".join(
        f'<span class="chip {"plus" if b["plus"] else "minus"}">{"有利" if b["plus"] else "不利"} {e(b["t"])}</span>' for b in m["buffs"]) + "</div>"


def match_title(m):
    return f'{T[m["home"]]["short"]} vs {T[m["away"]]["short"]}'


# ---------- トップ ----------
RANK_DESC = {"S": "今節もっとも根拠がそろった試合", "A": "根拠がそろった試合", "B": "やや傾きがある試合", "C": "どちらに転ぶか読みにくい試合"}


def side_of(m):
    return max((m["p_home"], "H"), (m["p_draw"], "D"), (m["p_away"], "A"))[1]


def match_card_labeled(m, up=""):
    h, a = T[m["home"]], T[m["away"]]
    sd = side_of(m)
    dim_h = " dim" if sd == "A" else ""
    dim_a = " dim" if sd == "H" else ""
    verdict = {"H": f"{e(h['short'])}の勝ち", "D": "引き分け", "A": f"{e(a['short'])}の勝ち"}[sd]
    prob = {"H": m["p_home"], "D": m["p_draw"], "A": m["p_away"]}[sd]
    segs = [("H", m["p_home"], f"{e(h['short'])}の勝ち"), ("D", m["p_draw"], "引き分け"), ("A", m["p_away"], f"{e(a['short'])}の勝ち")]
    bar = "".join(f'<i style="width:{p*100:.1f}%;background:{"var(--acc)" if k == sd else "var(--mid)"}"></i>' for k, p, _ in segs)
    lg = "".join(f'<span{" class=on" if k == sd else ""}>{t} {pct(p)}</span>' for k, p, t in segs)
    return f"""<a class="mcard" href="{up}match/{m['id']}.html">
<div class="when">{when(m)} ・ {e(venue(m))}</div>
<div class="tm"><div>
<div class="t{dim_h}"><i class="k" style="background:{h['colors'][0]}"></i><b>{e(h['name'])}</b><span class="tag">ホーム</span></div>
<div class="t{dim_a}"><i class="k" style="background:{a['colors'][0]}"></i><b>{e(a['name'])}</b><span class="tag">アウェイ</span></div></div>
<div><div class="g n{dim_h}">{m['score'][0]}</div><div class="g n{dim_a}">{m['score'][1]}</div></div></div>
<div class="verdict"><span>予想：<b>{verdict}</b></span><span class="pc">この結果になる確率 <b class="n">{pct(prob)}</b></span></div>
<div class="bar3" role="img" aria-label="{' '.join(f'{t}{pct(p)}' for _, p, t in segs)}">{bar}</div>
<div class="lg">{lg}</div>
</a>"""


def match_card(m, up=""):
    h, a = T[m["home"]], T[m["away"]]
    ch, ca = tcol(h["id"]), tcol(a["id"])
    sd = side_of(m)
    on = lambda k: ' class="on"' if k == sd else ""
    late = f"・第{m['round']}節の延期分" if m.get('round', D['round']) != D['round'] else ""
    return f"""<div class="match-card" style="--ch:{ch};--ca:{ca}">
<div class="top"><span class="rank rank-{m['rank']}">{m['rank']}</span><span class="venue">{e(venue(m))}</span><span class="when">{when(m)}{late}</span></div>
<div class="teams"><a class="tn" href="{up}team/{h['id']}.html" style="font-size:{nfs(h['name'])}px">{e(h['name'])}</a><span class="n sc">{m['score'][0]}<span>–</span>{m['score'][1]}</span><a class="tn" href="{up}team/{a['id']}.html" style="font-size:{nfs(a['name'])}px">{e(a['name'])}</a></div>
{probbar(m)}
<div class="problabels"><span{on("H")}>{e(h['short'])} <b class="n">{pct(m['p_home'])}</b></span><span{on("D")}>分け <b class="n">{pct(m['p_draw'])}</b></span><span{on("A")}>{e(a['short'])} <b class="n">{pct(m['p_away'])}</b></span></div>
<a class="go" href="{up}match/{m['id']}.html" aria-label="{e(h['short'])} 対 {e(a['short'])} の予想の根拠を見る">根拠<span aria-hidden="true"> ›</span></a>
</div>"""


def grouped_cards(ms, up=""):
    out = []
    for r in "SABC":
        g = [m for m in ms if m["rank"] == r]
        if g:
            out.append(f'<div class="gh"><span class="rank rank-{r}">{r}</span>{r}ランク<small>{RANK_DESC[r]} ・ {len(g)}試合</small></div>' + "".join(match_card_labeled(m, up) for m in g))
    return "".join(out)


def build_index():
    ms = D["matches"]
    top = ms[0]
    cards = "".join(match_card(m) for m in ms[1:])
    rank_of_team = {x["id"]: x["rank"] for x in D["standings"]}
    goals = max(ms, key=lambda m: m["xg"][0] + m["xg"][1])
    draw = max(ms, key=lambda m: m["p_draw"])
    def upset(m):
        under = m["home"] if rank_of_team[m["home"]] > rank_of_team[m["away"]] else m["away"]
        return (m["p_home"] if under == m["home"] else m["p_away"]), under
    up_m = max(ms, key=lambda m: upset(m)[0])
    up_p, up_t = upset(up_m)
    def hl(label, m, value, note_):
        return (f'<a class="hl" href="match/{m["id"]}.html"><span class="hl-k">{label}</span>'
                f'<span class="hl-m">{e(T[m["home"]]["short"])} vs {e(T[m["away"]]["short"])}</span>'
                f'<span class="hl-v"><b class="n">{value}</b><small>{note_}</small></span></a>')
    highlights = (hl("ゴールが一番多そう", goals, f'{goals["xg"][0] + goals["xg"][1]:.1f}', "予想される合計得点")
                  + hl("引き分けになりやすい", draw, pct(draw["p_draw"]), "引き分けの確率")
                  + hl("下位チームに勝機", up_m, pct(up_p), f'{T[up_t]["short"]}（{rank_of_team[up_t]}位）が勝つ確率'))
    injs = [i for m in ms for i in m["injuries"]]
    seen = set(); inj_rows = ""
    for i in injs:
        k = (i["team_id"], i["player"])
        if k in seen: continue
        seen.add(k)
        inj_rows += f'<div class="row">{kit(i["team_id"])}<span style="flex:1;font-size:13px"><b>{e(T[i["team_id"]]["short"])}</b> {e(i["player"])}（{e(i["reason"])}）</span><span class="sub" style="font-size:12px">{e(i["status"])}</span></div>'
    inj_block = f'<section class="panel"><h2>今節の欠場・出場微妙</h2><p class="lead">予想にも反映しています</p>{inj_rows}</section>' if inj_rows else ""
    body = f"""<main>
<section class="hero top-hero" aria-labelledby="hero-t" style="--ch:{tcol(top['home'])};--ca:{tcol(top['away'])}">
<div class="hero-head"><span class="rank rank-{top['rank']}">{top['rank']}</span><div><b id="hero-t">{top['rank']}ランク予想</b><small>今節もっとも根拠がそろった試合 ・ {when(top)}</small></div></div>
{versus(top, mark_win=True)}
{chips(top)}
<a class="btn" href="match/{top['id']}.html">予想の根拠を見る<span aria-hidden="true">→</span></a>
</section>
<div class="list-head"><div><h1>J1 第{D['round']}節 全試合のスコア予想</h1><p>自信度の高い順 ・ チーム名をタップでチームのデータへ</p></div><a class="more-link" href="about.html">予想の仕組み ›</a></div>
<div class="cards">{cards}</div>
<a class="panel" href="toto.html" style="display:flex;align-items:center;gap:10px;margin-top:22px"><span style="flex:1"><b style="font-size:15px">toto予想（1・0・2）</b><br><span class="sub" style="font-size:12px">今節のJ1全試合のおすすめとダブル候補</span></span><span aria-hidden="true" style="color:var(--acc);font-size:20px">›</span></a>
<a class="panel" href="accuracy.html" style="display:flex;align-items:center;gap:10px;margin-top:12px"><span style="flex:1"><b style="font-size:15px">的中率の推移</b><br><span class="sub" style="font-size:12px">外れた節も含めて、節ごとの成績を全部公開</span></span><span aria-hidden="true" style="color:var(--acc);font-size:20px">›</span></a>
<section class="panel" style="margin-top:12px"><h2>今節の見どころ</h2><p class="lead">今節の予想データから</p>{highlights}</section>
{inj_block}
</main>"""
    page("index.html", f"J1 第{D['round']}節 スコア予想・勝敗予想（{count_label(ms, D['round'])}）｜{SITE}",
         f"J1第{D['round']}節（{count_label(ms, D['round'])}）のスコア予想と勝敗確率。今節の見どころや欠場者、得点力・守備力など予想の根拠データも掲載。", body, "top",
         [{"@context": "https://schema.org", "@type": "WebSite", "name": SITE, "alternateName": ["J1予想ラボ", "j1-score-lab.pages.dev"], "url": CFG["base_url"].rstrip("/") + "/", "inLanguage": "ja"},
          {"@context": "https://schema.org", "@type": "Organization", "name": SITE, "url": CFG["base_url"].rstrip("/") + "/",
           "logo": CFG["base_url"].rstrip("/") + "/icon-512.png", "email": "j1scorelab.official@gmail.com"}])


# ---------- 過去の対戦成績（2024年・2025年・百年構想・今季） ----------
_H2H = None


def all_results():
    global _H2H
    if _H2H is None:
        import csv
        out = []
        for f in sorted((ROOT / "data" / "history").glob("*.csv")):
            for r in csv.DictReader(open(f, encoding="utf-8")):
                comp = "百年構想リーグ" if "百年" in r["シーズン"] else f"{r['シーズン']}年J1"
                out.append({"date": r["日付"], "home": r["ホーム"], "away": r["アウェイ"], "hg": int(r["ホーム得点"]), "ag": int(r["アウェイ得点"]), "comp": comp})
        raw = json.loads((ROOT / "data" / "raw.json").read_text(encoding="utf-8"))
        for f in raw["fixtures"]:
            if f["status"] == "FT":
                out.append({"date": f["date"][:10], "home": f["home_id"], "away": f["away_id"], "hg": f["home_goals"], "ag": f["away_goals"], "comp": f"今季 第{f['round']}節"})
        _H2H = sorted(out, key=lambda x: x["date"], reverse=True)
    return _H2H


def h2h_block(hid, aid, before=None):
    """2チームの過去の対戦（新しい順）と、ホーム側から見た通算の勝敗。before（YYYY-MM-DD）より前の試合だけ。"""
    games = [g for g in all_results() if {g["home"], g["away"]} == {hid, aid} and (before is None or g["date"] < before)]
    if not games:
        return "", "これまでの対戦データはありません（2024年以降）。"
    w = sum(1 for g in games if (g["hg"] > g["ag"]) == (g["home"] == hid) and g["hg"] != g["ag"])
    d = sum(1 for g in games if g["hg"] == g["ag"])
    l = len(games) - w - d
    rows = "".join(f'<div class="li"><span>{g["date"].replace("-", "/")}<small class="sub" style="margin-left:6px">{e(g["comp"])}</small></span>'
                   f'<span>{e(T[g["home"]]["short"]) if g["home"] in T else ""} <b class="n">{g["hg"]}–{g["ag"]}</b> {e(T[g["away"]]["short"]) if g["away"] in T else ""}</span></div>' for g in games[:8])
    summary = f"2024年以降の対戦は{len(games)}試合で、{T[hid]['short']}から見て{w}勝{d}分{l}敗です。"
    return rows, summary


def md(iso):
    x = datetime.fromisoformat(iso)
    return f"{x.month}/{x.day}"



def related_columns(team_ids=(), match_id=None, up="../"):
    """コラムの頭の teams:（チームID）や matches:（試合ID）から、関連コラムのリンク欄を作る。"""
    try:
        import columns as _c
        arts = _c.load(ROOT)
    except Exception as ex:
        print(f"関連コラムを読めませんでした: {ex}")
        return ""
    hit = []
    for a in arts:
        ms = a.get("matches", "").split()
        ts = a.get("teams", "").split()
        if (match_id and match_id in ms) or any(t in ts for t in team_ids):
            hit.append(a)
    if not hit:
        return ""
    lis = "".join(f'<div class="li"><a href="{up}column/{a["slug"]}.html" style="color:var(--ink)">{e(a["title"])}</a></div>' for a in hit[:4])
    return f'<section class="panel"><h2>関連コラム</h2>{lis}</section>'


# ---------- 的中率の推移 ----------
def accuracy_stats():
    """的中率ページの集計（予想ロジックは model.py のまま。ここは数えるだけ）。
    過去の検証：各節の試合を「その節の前までのデータだけ」で予想し直す（model.fit(fx, 節)）。
    ランク：その節の終わった試合の中で、自信度1位かつ50%以上ならS、ほかは rank_of。
    試合前の記録：data/prediction_log.json（公開後、試合前に保存した予想）。
    終わっていない試合（延期など）はどの集計にも入れない。"""
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import model as M
    raw = json.loads((ROOT / "data" / "raw.json").read_text(encoding="utf-8"))
    fx = raw["fixtures"]
    lp = ROOT / "data" / "prediction_log.json"
    log = json.loads(lp.read_text(encoding="utf-8")) if lp.exists() else {}
    res = lambda f: "H" if f["home_goals"] > f["away_goals"] else "D" if f["home_goals"] == f["away_goals"] else "A"
    played = sorted({f["round"] for f in fx if f["status"] == "FT"})
    rounds, allm = [], []
    for r in played:
        m = M.fit(fx, r)
        if not m:
            continue
        done = [f for f in fx if f["round"] == r and f["status"] == "FT"]
        ms = []
        for f in done:
            p = M.predict(m, f["home_id"], f["away_id"])
            ms.append({"id": f["id"], "conf": max(p["p_home"], p["p_draw"], p["p_away"]), "side": p["side"], "act": res(f),
                       "hit": p["side"] == res(f), "ex": tuple(p["score"]) == (f["home_goals"], f["away_goals"])})
        ms.sort(key=lambda x: -x["conf"])
        for i, x in enumerate(ms):
            x["rank"] = "S" if i == 0 and x["conf"] >= .5 else M.rank_of(x["conf"])
        lv = [(f, log[f["id"]]) for f in done if f["id"] in log]
        s_ = [x for x in ms if x["rank"] == "S"]
        rounds.append({"r": r, "n": len(ms), "h": sum(x["hit"] for x in ms), "ex": sum(x["ex"] for x in ms),
                       "home": sum(x["act"] == "H" for x in ms),
                       "s": ("○" if s_[0]["hit"] else "×") if s_ else "なし",
                       "left": sum(1 for f in fx if f["round"] == r and f["status"] != "FT"),
                       "ln": len(lv), "lh": sum(1 for f, x in lv if x["side"] == res(f))})
        allm += ms
    lv = [(f, log[f["id"]]) for f in fx if f["status"] == "FT" and f["id"] in log]
    bt = {x["id"]: x for x in allm}
    same = all(bt.get(f["id"], {}).get("side") == x["side"] for f, x in lv)
    rank = {k: (sum(x["hit"] for x in allm if x["rank"] == k), sum(1 for x in allm if x["rank"] == k)) for k in "SABC"}
    return {"rounds": rounds, "n": len(allm), "h": sum(x["hit"] for x in allm), "ex": sum(x["ex"] for x in allm),
            "home": sum(x["act"] == "H" for x in allm), "draw": sum(x["act"] == "D" for x in allm),
            "pick_h": sum(x["side"] == "H" for x in allm), "pick_a": sum(x["side"] == "A" for x in allm), "pick_d": sum(x["side"] == "D" for x in allm),
            "rank": rank, "ln": len(lv), "lh": sum(1 for f, x in lv if x["side"] == res(f)),
            "ls": [(x["side"] == res(f)) for f, x in lv if x.get("rank") == "S"], "same": same}


def p1(k, n):
    return f"{k / n * 100:.1f}%" if n else "–"


def build_accuracy():
    """的中率の推移。良く見せるためではなく、実績と集計方法をそのまま公開するページ。"""
    A = accuracy_stats()
    R = A["rounds"]
    if not R:
        return
    last = R[-1]["r"]
    sh, sn = A["rank"]["S"]
    lsh, lsn = sum(A["ls"]), len(A["ls"])
    tile = lambda k, v, sub, extra="": (f'<div class="kt"><small>{k}</small><b class="n">{v}</b><span>{sub}</span>{extra}</div>')
    tiles = ('<div class="ktiles">'
             + tile("勝敗の的中率", p1(A["h"], A["n"]), f'{A["h"]} / {A["n"]}試合')
             + tile("スコアぴったり", p1(A["ex"], A["n"]), f'{A["ex"]} / {A["n"]}試合')
             + tile("Sランクの的中率", p1(sh, sn), f'{sh} / {sn}試合', f'<em>試合前の記録 {lsh} / {lsn}試合</em>' if lsn else "")
             + tile("試合前に記録した予想", p1(A["lh"], A["ln"]), f'{A["lh"]} / {A["ln"]}試合', '<em>試合数が少なく、ぶれが大きい</em>')
             + '</div>')
    explain = (f'<div class="kexp"><p><b>過去の検証</b>（上の3つ）：第1節〜第{last}節の終わった試合を、各節の試合前までのデータだけで予想し直した結果です。</p>'
               f'<p><b>試合前の記録</b>（右下）：サイト公開後、試合が始まる前に保存した予想そのものの結果です。</p>'
               f'<p>2つは別の集計です。数字を足し合わせたり、比べ合ったりはしていません。</p></div>')
    # ランク別
    def rbar(k):
        h, n = A["rank"][k]
        w = h / n * 100 if n else 0
        note = "（試合数が少ない）" if 0 < n < 20 else ""
        return (f'<div class="rb"><span class="rank rank-{k}">{k}</span><div class="rb-bar"><i style="width:{w:.1f}%"></i></div>'
                f'<b class="n">{p1(h, n)}</b><small>{h} / {n}試合{note}</small></div>')
    ranks = "".join(rbar(k) for k in "SABC")
    # グラフ：節ごとの的中率（棒）、通算（白線）、ホーム勝ち固定の通算（点線）
    W, H, L, T_, B_ = 360, 220, 34, 10, 20
    ph = H - T_ - B_
    bw = (W - L) / len(R)
    y = lambda v: T_ + (1 - v) * ph
    grid = "".join(f'<line x1="{L}" x2="{W}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="#5B45AD" stroke-width="1"/>'
                   f'<text x="{L - 6}" y="{y(v) + 4:.1f}" font-size="11" fill="#D3C9F7" text-anchor="end">{int(v * 100)}%</text>' for v in (0, .5, 1))
    bars = "".join(f'<rect x="{L + i * bw + 1.5:.1f}" y="{y(x["h"] / x["n"]):.1f}" width="{bw - 3:.1f}" height="{(x["h"] / x["n"]) * ph:.1f}" rx="1.5" fill="#6B58C9"/>'
                   f'<text x="{L + i * bw + bw / 2:.1f}" y="{H - 6}" font-size="10" fill="#D3C9F7" text-anchor="middle">{x["r"]}</text>' for i, x in enumerate(R))
    ch = cn = chome = 0
    cum, cumh = [], []
    for x in R:
        ch += x["h"]; cn += x["n"]; chome += x["home"]
        cum.append(ch / cn); cumh.append(chome / cn)
    pts = lambda vs: " ".join(f'{L + i * bw + bw / 2:.1f},{y(v):.1f}' for i, v in enumerate(vs))
    svg = (f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="節ごとの勝敗の的中率と、通算の的中率、ホーム勝ち固定の通算">'
           f'{grid}{bars}<polyline points="{pts(cumh)}" fill="none" stroke="#FF8FAD" stroke-width="2" stroke-dasharray="5 4"/>'
           f'<polyline points="{pts(cum)}" fill="none" stroke="#CCFF4D" stroke-width="2.5"/></svg>')
    legend = ('<div class="lgd"><span><i class="b"></i>節ごとの的中率</span><span><i class="l"></i>通算の的中率</span>'
              '<span><i class="d"></i>ホーム勝ち固定（通算）</span></div>')
    # 表
    def tr(x):
        left = f'<small class="lf">{x["left"]}試合未消化</small>' if x["left"] else ""
        lv = f'{x["lh"]}/{x["ln"]}' if x["ln"] else "–"
        s_cls = {"○": "ok", "×": "ng"}.get(x["s"], "")
        return (f'<tr><td class="n">{x["r"]}{left}</td><td class="n">{x["h"]}/{x["n"]}</td><td class="n">{p1(x["h"], x["n"])}</td>'
                f'<td class="n">{x["ex"]}</td><td class="{s_cls}">{x["s"]}</td><td class="n">{lv}</td></tr>')
    trs = "".join(tr(x) for x in reversed(R))
    left_total = sum(x["left"] for x in R)
    body = f"""<main>
<div class="about-hero"><h1>的中率の推移</h1><p>J1の全試合の勝敗予想が当たったかを、外れた節も含めてすべて公開しています。数字はすべて試合数つきで、小数点1桁まで載せています。</p></div>
<section class="panel"><h2>今季の成績<span class="hint">第{last}節まで</span></h2>{tiles}{explain}</section>
<section class="panel"><h2>ランク別の的中率</h2><p class="lead">予想の自信度（S・A・B・C）ごとの、過去の検証での的中率です</p>{ranks}
<p class="sub" style="font-size:12px;margin:8px 0 0">Sランクは各節で一番自信のある1試合（確率50%以上のときだけ）です。試合数が少ないランクは、数試合の当たり外れで数字が大きく動きます。</p></section>
<section class="panel"><h2>的中率の推移</h2>{legend}{svg}
<p class="sub" style="font-size:12px;margin:8px 0 0">ホーム勝ち固定は、同じ{A["n"]}試合ですべて「ホームの勝ち」を選んだ場合の通算です（{p1(A["home"], A["n"])}、{A["home"]} / {A["n"]}試合）。同じ試合での過去の実績を並べたもので、今後もこの差が続くことを示すものではありません。</p></section>
<section class="panel"><h2>節ごとの記録</h2><div class="article acc-tbl"><div class="tbl"><table><thead><tr><th>節</th><th>的中</th><th>率</th><th>ぴったり</th><th>S</th><th>試合前</th></tr></thead><tbody>{trs}</tbody></table></div></div>
<p class="sub" style="font-size:12px;margin:8px 0 0">「S」はその節のSランク予想の結果（○的中・×不的中・なし＝Sランクを出さなかった節）。「試合前」は試合前に記録した予想の的中数です。{f"未消化の試合（延期など）は、試合が終わるまでどの集計にも入れていません。" if left_total else ""}</p></section>
<section class="panel"><h2>集計方法と注意事項</h2><ul class="mth">
<li>的中は「勝ち・引き分け・負け」の結果が予想と同じだった試合です。リーグ戦の試合結果で判定しています。</li>
<li>{"今季のモデルは、どの試合もホーム勝ちかアウェイ勝ちを予想していて、<b>引き分けを予想した試合はありません</b>。" if not A["pick_d"] else f"今季、引き分けを予想した試合は{A['pick_d']}試合です。"}予想の内訳は、ホーム勝ち{A["pick_h"]}試合・アウェイ勝ち{A["pick_a"]}試合{f"・引き分け{A['pick_d']}試合" if A["pick_d"] else ""}です。</li>
<li>実際に引き分けた{A["draw"]}試合は、すべて不的中として数えています。引き分けを狙っても当たりが増えなかったことは<a href="column/toto-draw.html">totoのコラム</a>で検証しています。</li>
<li>過去の検証は、終わった試合をその節の前までのデータだけで予想し直したもので、結果を見て数字を動かしてはいません。{"公開後に記録した予想は、あとから計算し直しても勝敗の予想がすべて同じでした。" if A["same"] else "公開後に記録した予想と、あとからの計算で勝敗の予想が違う試合があります（試合前の欠場情報などが入るため）。"}</li>
<li>延期になった試合は、もとの節に入れて集計します。未消化の試合は、終わった後の更新で自動的に集計に入ります。</li>
<li>予想は統計モデルによる確率で、結果を保証するものではありません。</li></ul></section>
<section class="panel"><h2>関連ページ</h2><div class="li"><a href="about.html" style="color:var(--ink)">予想の仕組み</a></div><div class="li"><a href="column/how-it-works.html" style="color:var(--ink)">J1の勝敗予想はどう計算している？</a></div><div class="li"><a href="column/s-rank.html" style="color:var(--ink)">Sランク予想は本当に当たる？</a></div></section>
</main>"""
    tot_n, tot_h = A["n"], A["h"]
    page("accuracy.html", f"J1予想の的中率の推移（第{last}節まで{pct(tot_h / tot_n)}）｜{SITE}",
         f"J1スコア予想ラボの勝敗予想の的中率を節ごとに公開。第{last}節まで{tot_n}試合で{pct(tot_h / tot_n)}、外れた節も含めてすべて載せています。", body, "")


# ---------- 試合詳細 ----------
def build_match(m):
    h, a = T[m["home"]], T[m["away"]]
    pts = "".join(f'<div class="row" style="align-items:flex-start;padding:8px 0"><span class="n" style="color:var(--acc)">{i:02d}</span><span>{e(t)}</span></div>' for i, t in enumerate(m["points"], 1))
    mx = max(s["p"] for s in m["top_scores"])
    color = {"H": "var(--bar)", "D": "var(--mid)", "A": "var(--neg)"}
    odds = "".join(f'<div class="odds"><span class="n" style="font-size:16px">{s["s"]}</span><div class="bar"><i style="width:{s["p"]/mx*100:.0f}%;background:{color[s["side"]]}"></i></div><span class="n" style="text-align:right">{pct(s["p"])}</span></div>' for s in m["top_scores"])
    ha, aa = m["abilities"]
    pairs = [(ha[0], aa[0], "得点力"), (ha[1], aa[1], "守備力"), (ha[2], aa[2], "直近の調子"), (ha[3], aa[4], "会場別の強さ")]
    ab = "".join(f'<div class="vs-stat"><span class="n a">{x["v"]}</span><div class="l"><i style="width:{x["v"]}%"></i></div><span class="k">{k}</span><div class="r"><i style="width:{y["v"]}%"></i></div><span class="n b">{y["v"]}</span></div>' for x, y, k in pairs)
    form = lambda t: "".join(f'<div class="li"><span><span class="res res-{g["res"]}" style="margin-right:8px">{g["res_ja"]}</span>vs {e(T[g["opp"]]["short"])}（{"H" if g["venue"] == "home" else "A"}）</span><span class="n" style="font-size:15px;color:var(--ink)">{g["gf"]}–{g["ga"]}</span></div>' for g in t["last5"])
    rec = lambda r: f"{r[0]}勝{r[1]}分{r[2]}敗"
    h2h_rows, h2h_sum = h2h_block(m["home"], m["away"], m["date"][:10])
    h2h = f'<p class="sub" style="font-size:13px;margin:0 0 6px">{e(h2h_sum)}</p>{h2h_rows}'
    rk = {x["id"]: x["rank"] for x in D["standings"]}
    side = max((m["p_home"], "H"), (m["p_draw"], "D"), (m["p_away"], "A"))[1]
    fav = {"H": f"{h['short']}の勝ち", "D": "引き分け", "A": f"{a['short']}の勝ち"}[side]
    lead = (f"J1第{m['round']}節、{h['name']}（{rk.get(h['id'], '-')}位）と{a['name']}（{rk.get(a['id'], '-')}位）の一戦は、"
            + (f"日程は未定（決まりしだい反映）、会場は{venue(m)}。予想スコアは" if tbd(m) else f"{when(m, short=False)}に{venue(m)}でキックオフ。予想スコアは")
            + f"{m['score'][0]}-{m['score'][1]}で、"
            f"{h['short']}の勝ち{pct(m['p_home'])}・引き分け{pct(m['p_draw'])}・{a['short']}の勝ち{pct(m['p_away'])}と、{fav}がいちばん起こりやすいと見ています。{h2h_sum}")
    try:  # 見どころ（データだけから自動で作る。失敗してもページは作る）
        import highlights as _hl
        _raw = json.loads((ROOT / "data" / "raw.json").read_text(encoding="utf-8"))
        _g = [g for g in all_results() if {g["home"], g["away"]} == {m["home"], m["away"]} and g["date"] < m["date"][:10]]
        _hls = _hl.highlights(m, D, _raw, _g)
    except Exception as ex:
        print(f"見どころを作れませんでした {m['id']}: {ex}")
        _hls = []
    hl_html = (f'<section class="panel"><h2>この試合の見どころ</h2><p class="lead">今季の成績と過去の対戦から、データで分かることだけを自動でまとめています</p>'
               f'<ul style="margin:6px 0 0;padding-left:1.2em;font-size:14px;line-height:1.9">{"".join(f"<li>{e(t)}</li>" for t in _hls)}</ul></section>') if _hls else ""
    inj = "".join(f'<div class="li"><span>{e(T[i["team_id"]]["short"])} {e(i["player"])}（{e(i["reason"])}）</span><span>{e(i["status"])}</span></div>' for i in m["injuries"]) or '<p class="sub" style="font-size:13px;margin:0">入力されている欠場者はいません</p>'
    body = f"""<main>
<section class="hero">
<div class="hero-head"><span class="rank rank-{m['rank']}">{m['rank']}</span><div><b>{m['rank']}ランク予想</b><small>J1 第{m['round']}節 ・ {when(m, short=False)} ・ {e(venue(m))}</small></div></div>
<h1 class="sub" style="font-size:12px;font-weight:400;margin-top:12px">{e(h['name'])} vs {e(a['name'])} のスコア予想</h1>
{versus(m, '../')}
{chips(m)}
</section>
<section class="panel"><h2>予想のまとめ</h2><p style="font-size:14px;line-height:1.9;margin:0">{e(lead)}</p></section>
{hl_html}
{related_columns((m["home"], m["away"]), m["id"])}
<section class="panel"><h2>予想のポイント</h2>{pts}</section>
<section class="panel"><h2>スコア別の確率</h2><p class="lead">期待得点 {e(h['short'])} <span class="n">{m['xg'][0]}</span> ・ {e(a['short'])} <span class="n">{m['xg'][1]}</span></p>{odds}</section>
<section class="panel"><h2>予想の根拠</h2><p class="lead">タップで開閉 ・ 左＝{e(h['short'])} 右＝{e(a['short'])} ・ <a href="../about.html" style="color:var(--acc)">予想の仕組み ›</a></p>
<details class="acc" open><summary>能力値の比較<span class="hint">リーグ平均＝50</span></summary><div class="body">{ab}</div></details>
<details class="acc" open><summary>直近5試合<span class="hint">{e(h['short'])}</span></summary><div class="body">{form(h)}</div></details>
<details class="acc"><summary>直近5試合<span class="hint">{e(a['short'])}</span></summary><div class="body">{form(a)}</div></details>
<details class="acc"><summary>ホーム／アウェイ別</summary><div class="body"><div class="li"><span>{e(h['short'])}（ホーム）</span><span>{rec(h['home'])}</span></div><div class="li"><span>{e(a['short'])}（アウェイ）</span><span>{rec(a['away'])}</span></div></div></details>
<details class="acc" open><summary>過去の対戦成績<span class="hint">2024年以降</span></summary><div class="body">{h2h}</div></details>
<details class="acc"><summary>怪我人・出場停止<span class="hint">{len(m['injuries'])}名</span></summary><div class="body">{inj}</div></details>
</section>
</main>"""
    ld = {"@context": "https://schema.org", "@type": "SportsEvent", "name": f"{h['name']} vs {a['name']}",
          "startDate": m["date"], "location": {"@type": "Place", "name": venue(m)},
          "homeTeam": {"@type": "SportsTeam", "name": h["name"]}, "awayTeam": {"@type": "SportsTeam", "name": a["name"]},
          "sport": "Soccer", "eventStatus": "https://schema.org/EventScheduled", "url": CFG["base_url"].rstrip("/") + f"/match/{m['id']}",
          "description": f"J1第{m['round']}節 {h['name']}対{a['name']}のスコア予想と勝敗確率"}
    if tbd(m):  # 日程未定の試合は日時の構造化データを出さない（仮の日付を検索エンジンに伝えないため）
        ld = None
    page(f"match/{m['id']}.html", f"{h['name']} vs {a['name']} 予想・対戦成績（J1第{m['round']}節 {'日程未定' if tbd(m) else md(m['date'])}）｜{SITE}",
         f"{when(m)} {h['short']}対{a['short']}（{h['name']} vs {a['name']}）の予想スコアは{m['score'][0]}-{m['score'][1]}、{fav}{pct(max(m['p_home'], m['p_draw'], m['p_away']))}。過去の対戦成績や直近5試合など根拠データ付き。", body, "top", ld)


# ---------- 終わった試合（予想と結果の答え合わせ） ----------
def review_blocks(m, x):
    """data/match_review.json に記録がある試合だけ、振り返り欄を作る。(結果の下の欄, 試合前の見どころ, 時刻の表示)"""
    f = ROOT / "data" / "match_review.json"
    rv = json.loads(f.read_text(encoding="utf-8")).get(m["id"]) if f.exists() else None
    if not rv or x.get("status") != "FT" or "after" not in rv:
        return "", "", ""
    import review as _rv
    raw = json.loads((ROOT / "data" / "raw.json").read_text(encoding="utf-8"))
    diff, rec = _rv.review_lines(m, x, T, raw)
    ul = lambda ts: f'<ul style="margin:6px 0 0;padding-left:1.2em;font-size:14px;line-height:1.9">{"".join(f"<li>{e(t)}</li>" for t in ts)}</ul>'
    def at(iso):
        d_ = datetime.fromisoformat(iso)
        return f"{d_.month}/{d_.day} {d_.hour}:{d_.minute:02d}"
    b, a_ = rv["before"], rv["after"]
    out = f'<section class="panel"><h2>予想と結果の差</h2>{ul(diff)}</section>'
    if rec:
        out += f'<section class="panel"><h2>この試合で動いた記録</h2><p class="lead">今季のJ1リーグ戦だけの集計です（カップ戦などは含みません）</p>{ul(rec)}</section>'
    n_ = rv["other_games"]
    others = (f"この間にサイトへ反映した、他の{n_}試合の結果も含む変化です。この試合だけの影響ではありません。" if n_ > 0
              else "この間にサイトへ反映した試合は、この1試合だけです。")
    rows = ""
    for t in (m["home"], m["away"]):
        p, q = b[t], a_[t]
        cells = [("順位", f'{p["rank"]}位', f'{q["rank"]}位'), ("勝ち点", p["pts"], q["pts"])]
        for k, lab in (("p_title", "優勝確率"), ("p_releg", "降格確率")):
            if max(p[k], q[k]) >= 0.01:  # どちらも1%未満の確率は出さない
                cells.append((lab, pct(p[k]), pct(q[k])))
        rows += f'<h3 style="font-size:14px;margin:12px 0 2px">{e(T[t]["name"])}</h3>' + "".join(
            f'<div class="li"><span>{lab}</span><span>{f'<span class="n">{u}</span> → <b class="n">{v}</b>' if u != v else f'<b class="n">{v}</b>（変わらず）'}</span></div>' for lab, u, v in cells)
    out += (f'<section class="panel"><h2>試合前後の順位・確率</h2><p class="lead">{at(b["at"])} → {at(a_["at"])} にサイトで計算した数字</p>{rows}'
            f'<p class="sub" style="font-size:12px;line-height:1.7;margin:10px 0 0">{others}</p></section>')
    hl = (f'<section class="panel"><h2>試合前の見どころ</h2><p class="lead">{at(b["at"])}時点の内容を、そのまま残しています</p>{ul(rv["highlights"])}</section>') if rv["highlights"] else ""
    return out, hl, f'<p class="lead">{at(b["at"])}時点の予想です。試合後に書き換えていません</p>'


def build_archive():
    """data/archive/ に残した試合前の予想から、試合後のページを作る。今節の試合は通常の試合ページがあるので作らない。"""
    arc = ROOT / "data" / "archive"
    if not arc.exists():
        return
    current = {m["id"] for m in D["matches"]}
    result = {x["id"]: x for v in D["rounds"].values() for x in v}
    for f in sorted(arc.glob("*.json")):
        m = json.loads(f.read_text(encoding="utf-8"))
        if m["id"] in current or m["home"] not in T or m["away"] not in T:
            continue
        h, a = T[m["home"]], T[m["away"]]
        x = result.get(m["id"], {})
        done = x.get("status") == "FT"
        side = max((m["p_home"], "H"), (m["p_draw"], "D"), (m["p_away"], "A"))[1]
        verdict = {"H": f"{h['short']}の勝ち", "D": "引き分け", "A": f"{a['short']}の勝ち"}[side]
        if done:
            act = "H" if x["hg"] > x["ag"] else "D" if x["hg"] == x["ag"] else "A"
            exact = list(m["score"]) == [x["hg"], x["ag"]]
            hit = act == side
            mark = "スコアもぴったり的中" if exact else ("勝敗は的中" if hit else "予想は外れ")
            cls = "var(--acc)" if hit else "var(--neg)"
            res_block = (f'<section class="panel"><h2>結果と答え合わせ</h2>'
                         f'<div class="row" style="justify-content:space-between"><span>結果</span><b class="n" style="font-size:22px">{x["hg"]}–{x["ag"]}</b></div>'
                         f'<div class="row" style="justify-content:space-between"><span>予想</span><b class="n" style="font-size:22px">{m["score"][0]}–{m["score"][1]}</b></div>'
                         f'<div class="row" style="justify-content:space-between"><span>判定</span><b style="color:{cls}">{mark}</b></div></section>')
            title_tail = f"結果{x['hg']}-{x['ag']}と予想の答え合わせ"
            desc = f"{dt(m['date'], False)} {h['name']}対{a['name']}は{x['hg']}-{x['ag']}。試合前の予想は{m['score'][0]}-{m['score'][1]}（{verdict} {pct(max(m['p_home'], m['p_draw'], m['p_away']))}）で{mark}。"
        else:
            res_block = '<section class="panel"><h2>結果</h2><p class="sub" style="font-size:13px;margin:0">この試合の結果はまだ入っていません（延期・未入力など）。</p></section>'
            title_tail = "スコア予想"
            desc = f"{h['name']}対{a['name']}（J1第{m['round']}節）の試合前のスコア予想と確率。"
        mx = max(s_["p"] for s_ in m["top_scores"])
        color = {"H": "var(--bar)", "D": "var(--mid)", "A": "var(--neg)"}
        odds = "".join(f'<div class="odds"><span class="n" style="font-size:16px">{s_["s"]}</span><div class="bar"><i style="width:{s_["p"]/mx*100:.0f}%;background:{color[s_["side"]]}"></i></div><span class="n" style="text-align:right">{pct(s_["p"])}</span></div>' for s_ in m["top_scores"])
        pts = "".join(f'<div class="row" style="align-items:flex-start;padding:8px 0"><span class="n" style="color:var(--acc)">{i:02d}</span><span>{e(t)}</span></div>' for i, t in enumerate(m.get("points", []), 1))
        try:
            rv_html, rv_hl, rv_at = review_blocks(m, x)
        except Exception as ex:
            print(f"::warning::振り返り欄を作れませんでした {m['id']}: {ex!r}")
            rv_html = rv_hl = rv_at = ""
        body = f"""<main>
<section class="hero">
<div class="hero-head"><span class="rank rank-{m['rank']}">{m['rank']}</span><div><b>試合前の予想（{m['rank']}ランク）</b><small>J1 第{m['round']}節 ・ {when(m, short=False)} ・ {e(m.get('venue') or h['stadium'])}</small></div></div>
<h1 class="sub" style="font-size:12px;font-weight:400;margin-top:12px">{e(h['name'])} vs {e(a['name'])} {title_tail}</h1>
<div class="versus">
<a class="team" href="../team/{h['id']}.html" style="--tc:{tcol(h['id'])}"><div class="name" style="font-size:{nfs(h['name'])}px">{e(h['name'])}</div><div class="meta">ホーム</div></a>
<p class="n big-score">{m['score'][0]}<span>–</span>{m['score'][1]}</p>
<a class="team" href="../team/{a['id']}.html" style="--tc:{tcol(a['id'])}"><div class="name" style="font-size:{nfs(a['name'])}px">{e(a['name'])}</div><div class="meta">アウェイ</div></a>
</div>
{probbar({**m})}
<div class="problabels"><span>{e(h['short'])}の勝ち <b class="n">{pct(m['p_home'])}</b></span><span>引き分け <b class="n">{pct(m['p_draw'])}</b></span><span>{e(a['short'])}の勝ち <b class="n">{pct(m['p_away'])}</b></span></div>
</section>
{res_block}{rv_html}{rv_hl}
<section class="panel"><h2>試合前の予想のポイント</h2>{rv_at}{pts or '<p class="sub" style="font-size:13px;margin:0">記録なし</p>'}</section>
<section class="panel"><h2>スコア別の確率（試合前）</h2><p class="lead">期待得点 {e(h['short'])} <span class="n">{m['xg'][0]}</span> ・ {e(a['short'])} <span class="n">{m['xg'][1]}</span></p>{odds}</section>
<section class="panel"><h2>過去の対戦成績</h2>{('<p class="sub" style="font-size:13px;margin:0 0 6px">' + e(h2h_block(m["home"], m["away"], m["date"][:10])[1]) + '</p>' + h2h_block(m["home"], m["away"], m["date"][:10])[0])}</section>
<section class="panel"><h2>この先のデータ</h2><p style="font-size:13px;margin:0"><a href="../team/{h['id']}.html" style="color:var(--acc)">{e(h['name'])}のデータ ›</a><br><a href="../team/{a['id']}.html" style="color:var(--acc)">{e(a['name'])}のデータ ›</a><br><a href="../index.html" style="color:var(--acc)">今節の予想 ›</a><br><a href="../results.html" style="color:var(--acc)">日程・結果 ›</a></p></section>
</main>"""
        ld = {"@context": "https://schema.org", "@type": "SportsEvent", "name": f"{h['name']} vs {a['name']}", "startDate": m["date"],
              "location": {"@type": "Place", "name": m.get("venue") or h["stadium"]},
              "homeTeam": {"@type": "SportsTeam", "name": h["name"]}, "awayTeam": {"@type": "SportsTeam", "name": a["name"]},
              "sport": "Soccer", "url": CFG["base_url"].rstrip("/") + f"/match/{m['id']}"}
        page(f"match/{m['id']}.html", f"{h['name']} vs {a['name']} {title_tail}（J1第{m['round']}節 {md(m['date'])}）｜{SITE}", desc, body, "top", ld)


# ---------- チーム ----------
def halftime(tid):
    """クラブ別の前半戦の記録（第20節終了時点で固定。data/team_halftime.json に書いたクラブだけ表示）"""
    try:
        x = json.loads((ROOT / "data" / "team_halftime.json").read_text(encoding="utf-8")).get(tid)
        if not x:
            return ""
        ps = "".join(f'<p style="font-size:14px;line-height:1.9;margin:0 0 10px">{e(p)}</p>' for p in x["p"])
        rows = "".join(f'<tr><td style="text-align:left">{e(a)}</td><td>{e(b)}</td><td class="n">{e(c)}</td></tr>' for a, b, c in x["rel"])
        h3 = lambda s: f'<h3 style="font-size:14px;margin:16px 0 4px">{s}</h3>'
        sm = lambda s: f'<p style="font-size:14px;line-height:1.9;margin:0">{e(s)}</p>'
        return (f'<section class="panel"><h2>{e(x["h"])}</h2><p class="lead">第20節終了時点の記録（2026年12月19日）。最新の順位と確率は、上の「今季まとめ」で毎朝更新しています。</p>{ps}'
                f'{h3("降格の確率の動き")}<table class="std"><thead><tr><th style="text-align:left">時点</th><th style="text-align:left">計算した日時（2026年）</th><th>降格の確率</th></tr></thead><tbody>{rows}</tbody></table>'
                '<p class="sub" style="font-size:12px;line-height:1.7;margin:8px 0 0">各時点での計算結果です。第16節の延期試合が、第17〜19節のあとは3試合、第20節のあとは1試合残った状態で計算しています。</p>'
                f'{h3("当サイトの予想の結果")}{sm(x["hit"])}{h3("残りの対戦相手")}{sm(x["left"])}'
                '<p class="sub" style="font-size:12px;line-height:1.7;margin:12px 0 0">予想勝ち点と当たり外れは、各試合の予想を、その節が始まる前の試合データだけを使って計算し直した「過去データでの検証」です。これからの的中を保証するものではありません。数字は四捨五入しています。</p></section>')
    except Exception as ex:
        print(f"::warning::前半戦の記録を表示できませんでした（{tid}）: {ex}")
        return ""


def build_team(t):
    nxt = next((m for m in D["matches"] if t["id"] in (m["home"], m["away"])), None)
    nx = ""
    if nxt:
        opp = T[nxt["away"] if nxt["home"] == t["id"] else nxt["home"]]
        home = nxt["home"] == t["id"]
        sc = nxt["score"] if home else nxt["score"][::-1]
        nx = f'<a class="panel" href="../match/{nxt["id"]}.html" style="display:block;border-left:4px solid {t["colors"][0]}"><p class="sub" style="margin:0;font-size:12px">次の試合 ・ {when(nxt)} {"ホーム" if home else "アウェイ"}</p><div style="display:flex;justify-content:space-between;align-items:center"><b style="font-size:15px">vs {e(opp["name"])}</b><span class="sub" style="font-size:12px">予想 <b class="n" style="font-size:22px;color:var(--ink)">{sc[0]}–{sc[1]}</b></span></div></a>'
    stats = "".join(f'<div class="stat"><span style="font-size:13px">{x["k"]}</span><div class="gauge"><i style="width:{x["v"]}%;background:{t["colors"][0] if t["colors"][0] not in ("#262626", "#111111") else "var(--bar)"}"></i></div><span class="n" style="text-align:right;font-size:16px">{x["v"]}</span></div>' for x in t["abilities"])
    mx = max([g["gf"] for g in t["goals_by_round"]] + [1])
    bars = "".join(f'<div><span class="n">{g["gf"]}</span><i style="height:{max(3, g["gf"]/mx*76):.0f}px;background:var(--bar);opacity:{1 if i == len(t["goals_by_round"]) - 1 else .55}"></i></div>' for i, g in enumerate(t["goals_by_round"]))
    arc = ROOT / "data" / "archive"
    def l5(g):
        mid = f'{t["id"]}-{g["opp"]}' if g["venue"] == "home" else f'{g["opp"]}-{t["id"]}'
        inner = f'<span class="res res-{g["res"]}">{g["res_ja"]}</span><span style="flex:1;font-size:13px">第{g["round"]}節 vs {e(T[g["opp"]]["name"])}（{"H" if g["venue"] == "home" else "A"}）</span><span class="n" style="font-size:16px">{g["gf"]}–{g["ga"]}</span>'
        return f'<a class="row" href="../match/{mid}.html">{inner}</a>' if (arc / f"{mid}.json").exists() else f'<div class="row">{inner}</div>'
    last5 = "".join(l5(g) for g in t["last5"])
    sim = D.get("simulation", {}).get("teams", {}).get(t["id"], {})
    w5 = sum(1 for g in t["last5"] if g["res"] == "W"); d5 = sum(1 for g in t["last5"] if g["res"] == "D")
    summ = (f"{t['name']}は第{D['round'] - 1}節終了時点で{t['rank']}位（{t['W']}勝{t['D']}分{t['L']}敗、勝点{t['Pts']}）。"
            f"得点{t['GF']}・失点{t['GA']}で、直近5試合は{w5}勝{d5}分{len(t['last5']) - w5 - d5}敗です。")
    if sim:
        pp = lambda x: "ほぼ0%" if x < 0.005 else pct(x)
        summ += f"残り試合を1万回シミュレーションすると、優勝の確率は{pp(sim['p_title'])}、降格の確率は{pp(sim['p_releg'])}、最終勝点の見込みは{sim['exp_pts']:.0f}です。"
    if nxt:
        opp_ = T[nxt["away"] if nxt["home"] == t["id"] else nxt["home"]]
        hm = nxt["home"] == t["id"]
        sc_ = nxt["score"] if hm else nxt["score"][::-1]
        pw = nxt["p_home"] if hm else nxt["p_away"]
        summ += f"次節は{'日程未定の試合で' if tbd(nxt) else when(nxt) + 'に'}{'ホーム' if hm else 'アウェイ'}で{opp_['name']}と対戦し、予想スコアは{sc_[0]}-{sc_[1]}（{t['short']}の勝ち{pct(pw)}）です。"
    body = f"""<main>
<section class="team-hero" style="background:{t['colors'][0]}">
<p style="margin:0;font-size:12px;opacity:.85;position:relative">ホーム：{e(t['stadium'])}</p>
<h1>{e(t['name'])}</h1>
<div class="stats"><div><b class="n">{t['rank']}<span style="font-size:14px">位</span></b><small>順位</small></div><div><b class="n">{t['Pts']}</b><small>勝点</small></div><div><b class="n">{t['W']}-{t['D']}-{t['L']}</b><small>勝-分-敗</small></div><div><b class="n">{t['GF']}-{t['GA']}</b><small>得点-失点</small></div></div>
</section>
{nx}
<section class="panel"><h2>{e(t['short'])}の今季まとめ</h2><p style="font-size:14px;line-height:1.9;margin:0">{e(summ)}</p><p style="font-size:13px;margin:8px 0 0"><a href="../season.html" style="color:var(--acc)">全チームの優勝・降格の確率 ›</a></p></section>{halftime(t["id"])}
{related_columns((t["id"],))}
<section class="panel"><h2>能力値</h2><p class="lead">リーグ平均＝50</p>{stats}</section>
<section class="panel"><h2>節ごとの得点</h2><p class="lead">直近10試合</p><div class="bars">{bars}</div></section>
<section class="panel"><h2>直近5試合</h2>{last5}</section>
<section class="panel"><h2>ホーム／アウェイ</h2><div class="li"><span>ホーム</span><span>{t['home'][0]}勝{t['home'][1]}分{t['home'][2]}敗</span></div><div class="li"><span>アウェイ</span><span>{t['away'][0]}勝{t['away'][1]}分{t['away'][2]}敗</span></div></section>
</main>"""
    page(f"team/{t['id']}.html", f"{t['name']} 今季成績と次節の予想・優勝/降格の確率｜{SITE}",
         f"{t['name']}の2026-27シーズン成績（{t['rank']}位・勝点{t['Pts']}）、次の試合のスコア予想、優勝・降格の確率、得点力・守備力などの能力値と直近5試合。", body, "ranking",
         {"@context": "https://schema.org", "@type": "SportsTeam", "name": t["name"], "sport": "Soccer",
          "memberOf": {"@type": "SportsOrganization", "name": "明治安田J1リーグ"}, "url": CFG["base_url"].rstrip("/") + f"/team/{t['id']}"})


def build_ranking():
    def ppg(r):
        n = sum(r)
        return (3 * r[0] + r[1]) / n if n else 0
    cats = [
        ("attack", "得点", "1試合平均得点", "1試合あたりに取った得点の平均。多いほど攻撃力が高い", lambda t: t["GF"] / max(1, t["P"]), True, "{:.2f}", "点"),
        ("defense", "失点", "1試合平均失点", "1試合あたりに取られた失点の平均。少ないほど守備が堅い", lambda t: t["GA"] / max(1, t["P"]), False, "{:.2f}", "点"),
        ("form", "調子", "直近5試合の勝点", "最近5試合で取った勝点の合計（満点は15点）", lambda t: sum({"W": 3, "D": 1, "L": 0}[g["res"]] for g in t["last5"]), True, "{:.0f}", "点"),
        ("home", "ホーム", "ホームでの1試合平均勝点", "ホームゲームで1試合あたりに取った勝点（満点は3点）", lambda t: ppg(t["home"]), True, "{:.2f}", "点"),
        ("away", "アウェイ", "アウェイでの1試合平均勝点", "アウェイゲームで1試合あたりに取った勝点（満点は3点）", lambda t: ppg(t["away"]), True, "{:.2f}", "点"),
    ]
    toc = "".join(f'<a href="#{c[0]}">{c[1]}</a>' for c in cats)
    secs = []
    for cid, short, title, desc, fn, high, fmt, unit in cats:
        vals = {t["id"]: fn(t) for t in T.values()}
        ranked = sorted(T.values(), key=lambda t: -vals[t["id"]] if high else vals[t["id"]])
        hi, lo = max(vals.values()), min(vals.values())
        width = lambda v: (v / hi * 100 if hi else 0) if high else (lo / v * 100 if v else 100)
        row = lambda i, t: (f'<a class="rk" href="team/{t["id"]}.html"><span class="n no{" top" if i <= 3 else ""}">{i}</span>{kit(t["id"])}<span class="nm">{e(t["name"])}</span>'
                            f'<div class="gauge"><i style="width:{width(vals[t["id"]]):.0f}%"></i></div><span class="n v">{fmt.format(vals[t["id"]])}<small class="u">{unit}</small></span></a>')
        rows = "".join(row(i, t) for i, t in enumerate(ranked[:10], 1))
        if len(ranked) > 10:
            rows += '<details class="more"><summary>11位以下を見る</summary>' + "".join(row(i, t) for i, t in enumerate(ranked[10:], 11)) + "</details>"
        secs.append(f'<section class="panel" id="{cid}"><h2>{title}ランキング</h2><p class="lead">{desc}</p>{rows}</section>')
    gf = sorted(T.values(), key=lambda t: -t["GF"])[:5]
    ga = sorted(T.values(), key=lambda t: t["GA"])[:5]
    mini = lambda lst, key, unit: "".join(f'<a class="row" href="team/{t["id"]}.html"><span class="n" style="width:20px;color:var(--sub)">{i}</span>{kit(t["id"])}<span style="flex:1;font-weight:700;font-size:13px">{e(t["short"])}</span><span class="n" style="font-size:16px">{t[key]}</span><span class="sub" style="font-size:11px">{unit}</span></a>' for i, t in enumerate(lst, 1))
    body = f"""<main>
<div class="about-hero"><h1>J1 チーム別データランキング</h1><p>今季の成績を項目ごとにランキング。第{D['round']-1}節終了時点。</p></div>
<nav class="toc" aria-label="ランキングの種類">{toc}<a href="#goals">総得点・総失点</a></nav>
{''.join(secs)}
<section class="panel" id="goals"><h2>総得点・総失点</h2><p class="lead">今季の合計 ・ 総得点の多いトップ5</p>{mini(gf, "GF", "点")}<p class="lead" style="margin-top:14px">総失点の少ないトップ5</p>{mini(ga, "GA", "失点")}</section>
</main>"""
    page("ranking.html", f"J1 チーム別データランキング（平均得点・失点・勝点）｜{SITE}",
         "J1全チームの1試合平均得点・平均失点、直近5試合の勝点、ホーム/アウェイの平均勝点をランキングで比較。", body, "ranking")


def build_standings():
    rows = "".join(f'<tr><td class="n">{s["rank"]}</td><td><a href="team/{s["id"]}.html" style="display:flex;align-items:center;gap:6px">{kit(s["id"])}<b>{e(T[s["id"]]["short"])}</b></a></td><td class="n">{s["P"]}</td><td class="n">{s["W"]}</td><td class="n">{s["D"]}</td><td class="n">{s["L"]}</td><td class="n">{s["GF"]}</td><td class="n">{s["GA"]}</td><td class="n">{(lambda d: "±0" if d == 0 else f"{d:+d}")(s["GF"]-s["GA"])}</td><td class="n" style="color:var(--acc)">{s["Pts"]}</td></tr>' for s in D["standings"])
    body = f'<main><section class="panel"><h1 style="font-size:16px">J1リーグ 順位表</h1><p class="lead">{D["season"]}シーズン ・ 第{D["round"]-1}節終了時点</p><div style="overflow-x:auto"><table class="std"><thead><tr><th>順</th><th>チーム</th><th>試</th><th>勝</th><th>分</th><th>敗</th><th>得</th><th>失</th><th>差</th><th>点</th></tr></thead><tbody>{rows}</tbody></table></div></section></main>'
    page("standings.html", f"J1リーグ 順位表（第{D['round']-1}節終了時点）｜{SITE}", "J1リーグの最新順位表。勝点・得点・失点・得失点差と各チームのデータページへのリンク。", body, "standings")


def build_about():
    m = D["matches"][0]
    h, a = T[m["home"]], T[m["away"]]
    flow = "".join(f'<div class="st"><b class="n">{i}</b><div><strong>{t}</strong><span>{d}</span></div></div>' for i, (t, d) in enumerate([
        ("試合記録を集める", "今季・百年構想リーグ・2024〜2025年のJ1全試合の得点と失点、欠場者の情報を毎朝読み込む"),
        ("チームの強さを数字にする", "攻撃力と守備力を、リーグ平均と比べて計算（最近の試合ほど重視し、過去のシーズンも土台にする）"),
        ("期待得点を出す", "自分の攻撃力と相手の守備力から、何点取りそうかを計算"),
        ("スコアの確率を出す", "期待得点から各スコアの確率を出し、勝ち・分け・負けの確率と予想スコアを決定")], 1))
    body = f"""<main>
<div class="about-hero"><h1>予想の仕組み</h1><p>人の勘は入れず、試合記録だけを使った統計モデルで、毎朝すべての試合を計算し直しています。</p>
<div class="flow">{flow}</div></div>
<section class="panel"><h2>たとえば今節のSランク予想</h2>
<p style="margin:0;font-size:13px">{e(h['short'])}の期待得点は <b class="n">{m['xg'][0]}</b>、{e(a['short'])}は <b class="n">{m['xg'][1]}</b>。ここから計算すると、{e(h['short'])}の勝ち <b class="n">{pct(m['p_home'])}</b> ・ 引き分け <b class="n">{pct(m['p_draw'])}</b> ・ {e(a['short'])}の勝ち <b class="n">{pct(m['p_away'])}</b> となり、予想スコアは <b class="n" style="color:var(--acc)">{m['score'][0]}–{m['score'][1]}</b> です。</p>
<a class="btn" href="match/{m['id']}.html">この試合の根拠を見る<span aria-hidden="true">→</span></a></section>
<section class="panel rank-tbl"><h2>ランクの決め方</h2>
<div class="row"><span class="rank rank-S">S</span><b>今節で一番確率が高い試合</b><span>50%以上</span></div>
<div class="row"><span class="rank rank-A">A</span><b>かなり根拠がそろった試合</b><span>58%以上</span></div>
<div class="row"><span class="rank rank-B">B</span><b>やや傾きがある試合</b><span>46%以上</span></div>
<div class="row"><span class="rank rank-C">C</span><b>読みにくい試合</b><span>46%未満</span></div>
<p class="sub" style="font-size:12px;margin:8px 0 0">勝ち・分け・負けのうち一番高い確率で決めています。</p></section>
<section class="panel"><h2>もっとくわしく</h2><p style="margin:0;font-size:13px">使っているデータ、的中率、試して採用しなかった方法、予想にできないことまで、コラムでくわしく公開しています。</p>
<a class="btn" href="column/how-it-works.html">確率の出し方と的中率を読む<span aria-hidden="true">→</span></a></section>
<p class="sample-note">予想は確率であり、結果を保証するものではありません。</p>
</main>"""
    page("about.html", f"予想の仕組み｜{SITE}", "J1スコア予想ラボの予想方法。攻撃力・守備力から期待得点を出し、スコアの確率を計算する統計モデルをかんたんに解説。", body, "")


def season_summary(rows_):
    """表の上に置く一言まとめ。優勝争いの先頭と、降格の危険がいちばん高いチーム。"""
    (t1, v1), (t2, v2) = sorted(rows_, key=lambda x: -x[1]["p_title"])[:2]
    tr, vr = max(rows_, key=lambda x: x[1]["p_releg"])
    if v1["p_title"] >= 0.9:
        head = f'優勝は<b>{e(T[t1]["short"])}</b>がほぼ確実（{v1["p_title"]*100:.0f}%）'
    else:
        head = f'優勝争いは<b>{e(T[t1]["short"])}</b>がリード（{v1["p_title"]*100:.0f}%）、追うのは{e(T[t2]["short"])}（{v2["p_title"]*100:.0f}%）'
    tail = f'。降格の危険がいちばん高いのは<b>{e(T[tr]["short"])}</b>（{vr["p_releg"]*100:.0f}%）' if vr["p_releg"] >= 0.005 else ""
    return head + tail + "。"


def build_season():
    sim = D["simulation"]
    rows_ = sorted(sim["teams"].items(), key=lambda x: (x[1]["exp_rank"]))
    def cell(p, color):
        a = min(1, p * 1.6)
        ink = "color:#1C1B22;" if a * 0.85 >= 0.45 else ""
        return f'<span class="pc" style="{ink}background:color-mix(in srgb, {color} {a*85:.0f}%, transparent)">{p*100:.0f}%</span>' if p >= 0.005 else '<span class="pc sub">—</span>'
    rows = "".join(f'<a class="sim" href="team/{t}.html"><span class="n sub">{i}</span><span class="nm">{kit(t)}<span>{e(T[t]["short"])}</span></span>{cell(v["p_title"], "var(--acc)")}{cell(v["p_releg"], "var(--neg)")}<span class="n pts">{v["exp_pts"]:.0f}</span></a>' for i, (t, v) in enumerate(rows_, 1))
    def span(dist, lo=0.1, hi=0.9):
        acc, a_, b_ = 0, None, None
        for i, p in enumerate(dist, 1):
            acc += p
            if a_ is None and acc >= lo: a_ = i
            if b_ is None and acc >= hi: b_ = i
        return a_, b_
    N = len(rows_)
    rng = ""
    for t, v in rows_:
        a_, b_ = span(v["dist"])
        left, width = (a_ - 1) / N * 100, (b_ - a_ + 1) / N * 100
        rng += (f'<a class="rng" href="team/{t}.html"><span class="nm">{kit(t)}<span>{e(T[t]["short"])}</span></span>'
                f'<span class="track"><i class="zone" style="left:{(N-3)/N*100:.1f}%;width:{3/N*100:.1f}%"></i><i class="band" style="left:{left:.1f}%;width:{width:.1f}%;background:{tcol(t)}"></i></span>'
                f'<span class="n rv">{a_}〜{b_}位</span></a>')
    body = f"""<main>
<div class="about-hero"><h1>J1 順位予想（優勝・降格の確率）</h1><p class="season-sum">{season_summary(rows_)}</p><p>残り{sim['remaining']}試合を{sim['runs']:,}回シミュレーションした結果です。第{D['round']-1}節終了時点、毎朝更新。</p></div>
<section class="panel"><div class="sim head"><span></span><span>予想順位</span><span class="head-r">優勝する<br>確率</span><span class="head-r">降格する<br>確率</span><span class="head-r">予想<br>勝点</span></div>{rows}
<p class="sub" style="font-size:12px;margin:10px 0 0">シーズン終了時に1位になる確率と、下位{sim['relegation']}チーム（J2降格）に入る確率です。「—」は0.5%未満。</p></section>
<section class="panel"><h2>最終順位の予想範囲</h2><p class="lead">8割の確率でこの順位の範囲に入る見込み ・ 右端の赤い帯は降格圏</p>
<div class="rng rng-h"><span></span><span class="track-h"><span>1位</span><span>10位</span><span>20位</span></span><span></span></div>{rng}</section>
</main>"""
    page("season.html", f"J1 順位予想 優勝・降格の確率（第{D['round']-1}節終了時点）｜{SITE}",
         "J1リーグの残り試合を1万回シミュレーションし、各チームの優勝確率・上位確率・降格確率と予想勝点を算出。毎朝更新。", body, "season")


def build_results():
    rd = D["rounds"]
    cur, prev = D["round"], D["round"] - 1
    pred = {m["id"]: m for m in D["matches"]}
    archived = {f.stem for f in (ROOT / "data" / "archive").glob("*.json")} if (ROOT / "data" / "archive").exists() else set()
    def fx(x):
        if x["status"] == "FT":
            mid = f'<span class="m">{x["hg"]}–{x["ag"]}<small>終了</small></span>'
        elif x["id"] in pred:
            p = pred[x["id"]]["score"]
            mid = f'<span class="m pred">{p[0]}–{p[1]}<small>予想</small></span>'
        else:
            mid = (f'<span class="m" style="font-size:13px">未定<small>日程未定</small></span>' if tbd(x) else
                   f'<span class="m" style="font-size:13px">{dt(x["date"]).split(" ")[-1]}<small>{when(x, False)}</small></span>')
        inner = f'<span class="h">{e(T[x["home"]]["short"])}{kit(x["home"])}</span>{mid}<span class="a">{kit(x["away"])}{e(T[x["away"]]["short"])}</span>'
        return f'<a class="fx" href="match/{x["id"]}.html">{inner}</a>' if (x["id"] in pred or x["id"] in archived) else f'<div class="fx">{inner}</div>'
    def rlist(r):
        head = '<div class="fx fxh"><span class="h">ホーム</span><span class="m"></span><span class="a">アウェイ</span></div>'
        return head + "".join(fx(x) for x in rd.get(str(r), rd.get(r, [])))
    keys = sorted(int(k) for k in rd)
    first_date = lambda r: dt(rd.get(str(r), rd.get(r))[0]["date"], False)
    past = "".join(f'<details class="round"><summary>第{r}節<span>{first_date(r)}〜</span></summary>{rlist(r)}</details>' for r in reversed([k for k in keys if k < prev]))
    future = "".join(f'<details class="round"><summary>第{r}節<span>{first_date(r)}〜</span></summary>{rlist(r)}</details>' for r in [k for k in keys if cur < k <= cur + 3])
    body = f"""<main>
<div class="about-hero"><h1>J1 日程・結果</h1><p>試合結果と今後の日程。今節の試合はタップで予想の根拠へ。</p></div>
<section class="panel"><h2>今節 第{cur}節</h2><p class="lead">色付きの数字は予想スコア</p>{rlist(cur)}</section>
<section class="panel"><h2>前節 第{prev}節の結果</h2>{rlist(prev)}</section>
<section class="panel"><h2>この先の日程</h2>{future}</section>
<section class="panel"><h2>過去の結果</h2>{past}</section>
</main>"""
    page("results.html", f"J1 日程・結果（第{cur}節）｜{SITE}", f"J1リーグ第{prev}節の結果と第{cur}節以降の日程。今節の全試合はスコア予想付き。", body, "results")


# ---------- toto予想 ----------
# 過去の検証（2025年・百年構想・2026/27第1〜17節のうち、toto対象の週末64回・J1 618試合。2026/11/30時点）
TOTO_BACKTEST = {"rounds": 64, "plans": [(0, 1, 5.0), (1, 2, 5.4), (2, 4, 5.7), (3, 8, 6.1), (4, 16, 6.3)]}
TOTO_MARK = {"H": "1", "D": "0", "A": "2"}


def toto_lots():
    """data/input/toto.txt：1行に「節|くじの名前|回号|対象のJ1の試合ID…」。{節: [{name, no, ids}]}。"""
    f = ROOT / "data" / "input" / "toto.txt"
    out = {}
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.lstrip().startswith("#") or "|" not in line:
                continue
            p = [x.strip() for x in line.split("|")]
            if len(p) >= 3 and p[0].isdigit() and p[2].isdigit():
                out.setdefault(int(p[0]), []).append({"name": p[1], "no": int(p[2]), "ids": (p[3].split() if len(p) > 3 else [])})
    return out


def toto_numbers():
    """節ごとの見出し用の回号：J1の試合がいちばん多く入っているくじの「名前 第N回」。"""
    out = {}
    for r, lots in toto_lots().items():
        best = max(lots, key=lambda x: len(x["ids"]))
        if best["ids"]:
            out[r] = f"{best['name']} 第{best['no']}回"
    return out

def weekend_only(ms):
    """totoの対象は土日の試合。いちばん試合が多い週の土・日の試合だけを残す。
    金曜の試合はtotoの販売締切より前に行われるため対象外（例：toto第1673回は第15節の土曜7試合のみ）。平日開催・延期分も外す。"""
    from collections import Counter
    if not ms:
        return []
    wk = Counter(datetime.fromisoformat(m["date"]).isocalendar()[:2] for m in ms).most_common(1)[0][0]
    return [m for m in ms if datetime.fromisoformat(m["date"]).isocalendar()[:2] == wk and datetime.fromisoformat(m["date"]).weekday() >= 5]


def toto_plan(ms, k):
    """1つ選ぶなら確率がいちばん高い結果。ダブルは1番目と2番目の差が小さい試合から順に、2番目の結果を足す（過去64回でいちばん当たった方法）。"""
    rows = []
    for m in ms:
        p = {"H": m["p_home"], "D": m["p_draw"], "A": m["p_away"]}
        order = sorted(p, key=p.get, reverse=True)
        rows.append({"m": m, "p": p, "pick": order[0], "second": order[1], "gap": p[order[0]] - p[order[1]]})
    for i, r in enumerate(sorted(rows, key=lambda r: r["gap"])):
        r["dbl_rank"] = i + 1
    for r in rows:
        r["double"] = r["dbl_rank"] <= k
    return rows


def build_toto():
    cur = D["round"]
    nums = toto_numbers()
    ms = sorted(weekend_only(D["matches"]), key=lambda m: (m["date"], m["id"]))
    rows = toto_plan(ms, 2)
    exp1 = sum(r["p"][r["pick"]] for r in rows)
    exp2 = exp1 + sum(r["p"][r["second"]] for r in rows if r["double"])
    no = f"{nums[cur]} ・ " if cur in nums else ""
    lots = toto_lots().get(cur, [])
    in_lot = {}
    for lt in lots:
        for i_ in lt["ids"]:
            in_lot.setdefault(i_, []).append(lt["name"])
    def lot_line(lt):
        if not lt["ids"]:
            return f'<div class="li"><span>{e(lt["name"])} 第{lt["no"]}回</span><span class="sub">J1の試合は入っていません</span></div>'
        ms_ = [m for m in D["matches"] if m["id"] in lt["ids"]]
        return (f'<div style="padding:8px 0;border-top:1px solid var(--line,#44328A)"><b style="font-size:14px">{e(lt["name"])} 第{lt["no"]}回</b>'
                f'<p class="sub" style="font-size:13px;margin:2px 0 0;line-height:1.7">{e("、".join(T[m["home"]]["short"] + "-" + T[m["away"]]["short"] for m in ms_))}</p></div>')
    lots_html = (f'<section class="panel"><h2>今節のくじとJ1の試合</h2>{"".join(lot_line(x) for x in lots)}'
                 f'<p class="sub" style="font-size:11px;margin:8px 0 0">スポーツくじ公式サイトのくじ情報をもとに載せています。購入前に公式サイトで確認してください。</p></section>') if lots else ""
    t3h = '<span class="t3 t3h"><span>1</span><span>0</span><span>2</span></span>'
    trs = ""
    for i, r in enumerate(rows, 1):
        m = r["m"]; h, a = T[m["home"]], T[m["away"]]
        cells = ""
        for k in ("H", "D", "A"):
            cls = "pk" if k == r["pick"] else ("db" if r["double"] and k == r["second"] else "")
            cells += f'<span class="{cls}">{pct(r["p"][k])}</span>'
        note = ""
        if r["dbl_rank"] == 1:
            note = f'今節いちばんの接戦（{pct(r["p"][r["pick"]])} vs {pct(r["p"][r["second"]])}）：ダブル候補'
        elif r["double"]:
            note = f'接戦：{TOTO_MARK[r["second"]]} も押さえたい'
        elif m["rank"] == "S":
            note = "Sランク：今節いちばん自信あり"
        lot_names = [x for x in in_lot.get(m["id"], []) if "GOAL" not in x]
        if lot_names:
            note = ("／".join(lot_names) + "の対象") + (f"・{note}" if note else "")
        notehtml = f'<p class="note">{e(note)}</p>' if note else ""
        trs += (f'<div class="trow"><div class="l"><span class="no">{i}</span><a class="mt" href="match/{m["id"]}.html"><b>{e(h["short"])} <span class="sub" style="font-weight:400;font-size:12px">vs</span> {e(a["short"])}</b>'
                f'<small>{when(m)}</small></a><span class="t3">{cells}</span></div>{notehtml}</div>')
    if len(rows) < 10:
        trs += f'<p class="sub" style="font-size:12px;margin:8px 0 0">今節の土日開催は{len(rows)}試合です。金曜などの平日開催・延期の試合はtotoの対象外のため載せていません。</p>'
    dbl = sorted([r for r in rows if r["double"]], key=lambda r: r["dbl_rank"])
    dbl_names = " と ".join(f'{T[r["m"]["home"]]["short"]} vs {T[r["m"]["away"]]["short"]}' for r in dbl)
    more = sorted(rows, key=lambda r: r["dbl_rank"])[2:4]
    more_names = " と ".join(f'{T[r["m"]["home"]]["short"]} vs {T[r["m"]["away"]]["short"]}' for r in more)
    bt = {k: v for k, _, v in [(x[0], x[1], x[2]) for x in TOTO_BACKTEST["plans"]]}
    plans = (f'<div class="plan"><div class="h">シングルのみ<span class="k">1口</span></div><p>全部いちばん確率が高い結果を1つずつ。過去の検証では10試合中平均{bt[0]}試合的中。</p></div>'
             f'<div class="plan"><div class="h">接戦2試合をダブル<span class="badge">おすすめ</span><span class="k">4口</span></div><p>{e(dbl_names)} を2つ選ぶ。過去の検証では平均{bt[2]}試合的中。</p></div>'
             f'<div class="plan"><div class="h">接戦4試合をダブル<span class="k">16口</span></div><p>上の2試合に {e(more_names)} を追加。過去の検証では平均{bt[4]}試合的中。</p></div>')
    # 答え合わせ（予想の記録が残っている節だけ）
    log = json.loads((ROOT / "data" / "prediction_log.json").read_text(encoding="utf-8")) if (ROOT / "data" / "prediction_log.json").exists() else {}
    hist = ""
    for r in sorted((int(k) for k in D["rounds"]), reverse=True):
        if r >= cur:
            continue
        fx = [x for x in weekend_only(D["rounds"][str(r)]) if x["status"] == "FT" and x["id"] in log]
        if len(fx) < 5:
            continue
        hit = sum(("H" if x["hg"] > x["ag"] else "D" if x["hg"] == x["ag"] else "A") == log[x["id"]]["side"] for x in fx)
        tag = nums.get(r, "toto")
        hist += f'<div class="row"><span style="flex:1">第{r}節 <span class="sub" style="font-size:12px">（{tag}）</span></span><span><b class="n" style="color:var(--acc);font-size:16px">{hit}</b> <span class="sub">/ {len(fx)}試合</span></span></div>'
    if not hist:
        hist = '<p class="sub" style="font-size:13px;margin:0">答え合わせは第18節の結果から、ここに毎節たまっていきます。外れた節もそのまま載せます。</p>'
    body = f"""<main>
<div class="about-hero"><p class="sub" style="margin:0;font-size:12px">{no}J1 第{cur}節</p><h1>toto予想 1・0・2 と確率</h1>
<p class="toto-ans">おすすめ（上から順に）<b class="n">{"・".join(TOTO_MARK[r["pick"]] for r in rows)}</b></p>
<p>数字はその結果になる確率です。接戦の{len(dbl)}試合はダブルも候補です。</p></div>
<div class="tstats"><div><small>おすすめどおりなら</small><b>{exp1:.1f}<span>/{len(rows)}</span></b><small>試合的中の目安</small></div>
<div><small>接戦2試合をダブルなら</small><b>{exp2:.1f}<span>/{len(rows)}</span></b><small>試合的中の目安</small></div>
<div><small>過去{TOTO_BACKTEST['rounds']}回の検証</small><b>{bt[0]}<span>試合</span></b><small>1口の平均的中</small></div></div>
<section class="panel"><div class="l" style="display:flex;gap:8px;font-size:11px;color:var(--sub);padding-bottom:6px"><span style="width:22px">No.</span><span style="flex:1">ホーム vs アウェイ</span>{t3h}</div>{trs}</section>
<p class="tleg"><span><i style="background:var(--acc)"></i>おすすめ（いちばん確率が高い）</span><span><i style="border:1.5px solid var(--acc);box-sizing:border-box"></i>ダブルで足す候補</span></p>
<p class="sub" style="font-size:12px;margin:8px 16px 0;line-height:1.7">今節の土日に行われるJ1の試合を予想しています。どの試合がくじの対象になるかは回によって変わり、J1の試合が入らない回もあります。下の「今節のくじとJ1の試合」と公式サイトで確認してください。J2・J3の試合はデータ対象外です。</p>
{lots_html}
<section class="panel"><h2>買い方の例（J1の試合ぶん）</h2>{plans}<p class="sub" style="font-size:11px;margin:8px 0 0">J2・J3の試合の選び方で口数はさらに変わります。</p></section>
<section class="panel"><h2>予想の決め方</h2>
<p style="font-size:13px;margin:0">2025年・百年構想リーグ・今季のtoto対象{TOTO_BACKTEST['rounds']}回（J1 618試合）で、いろいろな選び方を試して一番当たった方法を使っています。</p>
<ul style="font-size:13px;padding-left:18px;margin:8px 0 0"><li>1つ選ぶなら、確率がいちばん高い結果（引き分けをわざと狙うと、かえって当たりにくくなりました）</li>
<li>ダブルは、1番目と2番目の確率の差が小さい試合（接戦）から順に、2番目の結果を足す</li></ul>
<p class="sub" style="font-size:11px;margin:8px 0 0">検証は終わった試合をあとから予想し直したもので、実際の購入成績ではありません。</p></section>
<section class="panel"><h2>答え合わせ（toto対象のJ1試合）</h2>{hist}</section>
<p class="sub" style="font-size:11px;margin:16px 16px 0;line-height:1.7">確率は統計モデルによる目安で、結果を保証するものではありません。toto は19歳未満の方は購入できません。くじは無理のない範囲でお楽しみください。当サイトは独立行政法人日本スポーツ振興センターとは関係ありません。</p>
</main>"""
    page("toto.html", f"toto予想 J1第{cur}節{f'（{nums[cur]}）' if cur in nums else ''} 1・0・2の確率とダブル候補｜{SITE}",
         f"{no}J1第{cur}節のtoto予想。対象のJ1全試合の1（ホーム勝ち）・0（引分）・2（アウェイ勝ち）の確率と、接戦のダブル候補。過去{TOTO_BACKTEST['rounds']}回の検証つき。", body, "toto")


def minify_css(css):
    """コメントと余分な空白を削って転送量を減らす。"""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    css = re.sub(r"\s+", " ", css)
    css = re.sub(r"\s*([{};,>])\s*", r"\1", css)
    return css.replace(";}", "}").strip()


def main():
    try:  # 振り返り欄の記録（失敗してもページは作る）
        import save_review
        save_review.run(ROOT, D, all_results())
    except Exception as ex:
        print(f"::warning::振り返り欄の記録に失敗しました: {ex!r}")
    if DIST.exists():
        shutil.rmtree(DIST)
    (DIST / "assets").mkdir(parents=True)
    (DIST / "assets" / "style.css").write_text(minify_css((ROOT / "assets" / "style.css").read_text(encoding="utf-8")), encoding="utf-8")
    for icon in (ROOT / "assets" / "icons").glob("*"):  # ファビコン（検索結果のサイト名の横に出る）
        shutil.copy(icon, DIST / icon.name)
    build_index()
    for m in D["matches"]:
        build_match(m)
    for t in T.values():
        build_team(t)
    build_ranking()
    build_standings()
    build_about()
    build_accuracy()
    build_season()
    build_results()
    build_toto()
    build_archive()
    import legal
    legal.build(page, SITE)
    try:
        import columns
        n = columns.build(page, SITE, CFG, ROOT)
        print(f"columns: {n}")
    except Exception as ex:
        print(f"コラムのページは作れませんでした: {ex}")
    base = CFG["base_url"].rstrip("/")
    urls = [p.relative_to(DIST).as_posix() for p in DIST.rglob("*.html") if not p.relative_to(DIST).as_posix().startswith("share/")]
    (DIST / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
        "".join(f"<url><loc>{base}/{clean_url(u)}</loc><lastmod>{D['data_updated_at'][:10]}</lastmod></url>\n" for u in sorted(urls)) + "</urlset>\n", encoding="utf-8")
    (DIST / "robots.txt").write_text(f"User-agent: *\nAllow: /\nDisallow: /share/\nSitemap: {base}/sitemap.xml\n", encoding="utf-8")
    print(f"built {len(urls)} pages into {DIST}")
    try:  # X投稿用の画像づくり。失敗してもサイトの更新は続ける
        import share
        share.main()
    except Exception as ex:
        print(f"X投稿用の画像は作れませんでした（サイトは更新済み）: {ex}")
        try:  # 運営者ページとコラム画像が消えないよう、前回の版を戻す
            import subprocess
            for path in ("dist/share", "dist/column/img", "dist/og.png"):  # 1つずつ（無いものがあっても他は戻す）
                subprocess.run(["git", "checkout", "HEAD", "--", path], cwd=ROOT, timeout=60)
            print("前回の運営者ページ・画像を戻しました")
        except Exception as ex2:
            print(f"前回の版を戻せませんでした: {ex2}")
    clean_links()
    build_404()


if __name__ == "__main__":
    main()
