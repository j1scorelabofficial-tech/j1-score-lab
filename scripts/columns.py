"""data/columns/*.md からコラムのページ（column/〜.html と column/index.html）を作る。

記事ファイルの書き方:
    title: 記事のタイトル
    description: 検索結果に出る説明文（120字くらいまで）
    date: 2026-12-03
    slug: how-it-works          ← URL の名前（column/how-it-works.html）
    ---
    本文（Markdown）。### 見出し、- 箇条書き、| 表 |、**太字**、[リンク](URL)、> 引用 が使える。
    最後に「comment: 〜」の行を書くと「運営者のひとこと」として表示する（任意）。
ファイル名の先頭を 001- のような番号にしておくと、一覧で新しい順に並ぶ。
"""
import datetime
import html
import json
import re

e = html.escape


def _inline(s):
    s = e(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", lambda m: f'<a href="{m.group(2)}">{m.group(1)}</a>', s)
    return s


def md_to_html(text):
    out, lines, i = [], text.split("\n"), 0
    para = []

    def flush():
        if para:
            out.append("<p>" + "<br>".join(_inline(x) for x in para) + "</p>")
            para.clear()

    while i < len(lines):
        ln = lines[i].rstrip()
        if not ln.strip():
            flush(); i += 1; continue
        if ln.startswith("#"):
            flush()
            lvl = min(len(ln) - len(ln.lstrip("#")), 4)
            lvl = max(lvl, 2)
            out.append(f"<h{lvl}>{_inline(ln.lstrip('#').strip())}</h{lvl}>"); i += 1; continue
        if ln.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            if rows:
                head = "".join(f"<th>{_inline(c)}</th>" for c in rows[0])
                body = "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>" for r in rows[1:])
                out.append(f'<div class="tbl"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>')
            continue
        if re.match(r"^(- |\d+\. )", ln):
            flush()
            tag = "ol" if ln[0].isdigit() else "ul"
            items = []
            while i < len(lines) and re.match(r"^(- |\d+\. )", lines[i].rstrip()):
                items.append(re.sub(r"^(- |\d+\. )", "", lines[i].rstrip())); i += 1
            out.append(f"<{tag}>" + "".join(f"<li>{_inline(x)}</li>" for x in items) + f"</{tag}>")
            continue
        if ln.startswith(">"):
            flush()
            q = []
            while i < len(lines) and lines[i].startswith(">"):
                q.append(lines[i].lstrip(">").strip()); i += 1
            out.append("<blockquote>" + "<br>".join(_inline(x) for x in q) + "</blockquote>")
            continue
        para.append(ln.strip()); i += 1
    flush()
    return "\n".join(out)


def load(root):
    arts = []
    for f in sorted((root / "data" / "columns").glob("*.md")):
        raw = f.read_text(encoding="utf-8")
        if "\n---" not in raw:
            continue
        head, body = raw.split("\n---", 1)
        meta = {}
        for ln in head.splitlines():
            if ":" in ln:
                k, v = ln.split(":", 1)
                meta[k.strip()] = v.strip()
        comment = ""
        keep = []
        for ln in body.strip("\n").split("\n"):
            if ln.startswith("comment:"):
                comment = ln.split(":", 1)[1].strip()
            else:
                keep.append(ln)
        if not meta.get("title") or not meta.get("slug"):
            continue
        if meta.get("draft", "").lower() in ("yes", "true", "1"):
            continue
        meta["html"] = md_to_html("\n".join(keep))
        meta["comment"] = comment
        arts.append(meta)
    arts.sort(key=lambda a: a.get("date", ""), reverse=True)
    return arts


def build(page, site, cfg, root):
    arts = load(root)
    base = cfg["base_url"].rstrip("/")
    for a in arts:
        y, mo, d = (a.get("date", "") + "--").split("-")[:3]
        datestr = f"{y}年{int(mo)}月{int(d)}日" if mo and d else ""
        if a.get("updated") and a.get("updated") != a.get("date"):
            uy, umo, ud = (a["updated"].split("-") + ["", "", ""])[:3]
            datestr += f"（{int(umo)}月{int(ud)}日更新）"
        cm = f'<aside class="op-comment"><b>運営者のひとこと</b><p>{_inline(a["comment"])}</p></aside>' if a["comment"] else ""
        others = "".join(f'<li><a href="{o["slug"]}.html">{e(o["title"])}</a></li>' for o in arts if o is not a)[:4000]
        more = f'<section class="panel"><h2>ほかのコラム</h2><ul class="col-list">{others}</ul></section>' if others else ""
        body = f"""<main>
<nav class="crumbs" aria-label="パンくずリスト"><a href="../index.html">トップ</a> › <a href="index.html">コラム</a></nav>
<article class="article">
<header class="art-head"><span class="col-tag">{e(a.get("tag", "コラム"))}</span>
<h1>{e(a['title'])}</h1>
<p class="meta">{datestr} ・ 約{max(1, round(len(re.sub(r"<[^>]+>", "", a["html"])) / 500))}分で読めます ・ {e(site)}</p></header>
{a['html']}
{cm}
</article>
<section class="panel"><h2>関連ページ</h2><ul class="col-list"><li><a href="../index.html">今節のスコア予想</a></li><li><a href="../season.html">順位予想（優勝・降格の確率）</a></li><li><a href="../toto.html">toto予想</a></li></ul></section>
{more}
</main>"""
        ld = [{"@context": "https://schema.org", "@type": "Article", "headline": a["title"], "description": a.get("description", ""),
               "datePublished": a.get("date", ""), "dateModified": a.get("updated", a.get("date", "")),
               "author": {"@type": "Person", "name": f"{site} 運営者", "url": base + "/operator"},
               "publisher": {"@type": "Organization", "name": site, "url": base + "/", "logo": {"@type": "ImageObject", "url": base + "/icon-512.png"}},
               "image": [base + "/og.png"], "inLanguage": "ja", "mainEntityOfPage": f"{base}/column/{a['slug']}"},
              {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                  {"@type": "ListItem", "position": 1, "name": "トップ", "item": base + "/"},
                  {"@type": "ListItem", "position": 2, "name": "コラム", "item": base + "/column/"},
                  {"@type": "ListItem", "position": 3, "name": a["title"]}]}]
        og = cfg["base_url"].rstrip("/") + f"/column/img/{a['slug']}.png?v={a.get('updated') or a.get('date', '')}"
        page(f"column/{a['slug']}.html", f"{a['title']}｜{site}", a.get("description", a["title"]), body, "column", ld, og=og)
    today = datetime.date.today()
    cards = []
    for i, a in enumerate(arts):
        tag = e(a.get("tag", "コラム"))
        mins = max(1, round(len(re.sub(r"<[^>]+>", "", a["html"])) / 500))
        try:
            new = (today - datetime.date.fromisoformat(a.get("date", ""))).days <= 14
        except ValueError:
            new = False
        num = len(arts) - i
        cards.append(f'<a class="col-card" href="{a["slug"]}.html"><span class="col-no n">{num:02d}</span>'
                     f'<span class="col-tags"><span class="col-tag">{tag}</span>{'<span class="col-new">NEW</span>' if new else ""}</span>'
                     f'<b>{e(a["title"])}</b><span class="col-desc">{e(a.get("description", ""))}</span>'
                     f'<span class="col-foot"><span class="n">{e(a.get("date", "").replace("-", "."))}</span><span>約{mins}分で読めます</span><span class="col-go">読む →</span></span></a>')
    items = "".join(cards)
    if not items:
        items = '<p class="sub" style="padding:0 16px">準備中です。</p>'
    body = f"""<main>
<div class="col-hero"><span class="col-kicker n">COLUMN</span><h1>コラム</h1><p>J1のデータと予想の検証から分かったことを書いています。予想の仕組みや当たり外れも、すべて正直に公開しています。</p><span class="col-count">記事 <b class="n">{len(arts)}</b> 本</span></div>
<div class="col-cards">{items}</div>
</main>"""
    page("column/index.html", f"コラム｜{site}", "J1のデータと予想の検証から分かったことをまとめたコラム。予想の仕組み、的中率、優勝・降格の確率など。", body, "column")
    return len(arts)
