"""Football LAB（football-lab.jp）からチームの試合別データ（シュート数・AGI・KAGI・チャンス構築率）を集める。

予想の計算には一切使わない「検証用のデータ集め」。結果は data/stats/fl_matches.csv に保存する。
- 初回（ファイルが無いとき）は 2024・2025・百年構想・今季をまとめて取る（約90ページ、1ページ2秒あける）
- 2回目以降は今季分だけ取り直す（20ページ）
失敗しても何も壊さない（呼び出し側で例外を握りつぶす）。robots.txt は全ページ許可（Disallow 空）。
"""
import csv
import html
import re
import time
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "stats" / "fl_matches.csv"
BASE = "https://www.football-lab.jp"
UA = {"User-Agent": "Mozilla/5.0 (j1-score-lab research; contact via github)"}
# (シーズン名, URLのyear, チーム一覧を取るサマリーページ)
SEASONS = [
    ("2026", "", ["/summary/team_ranking/j1/?year=2026&data=kagi"]),
    ("sp", "100", ["/summary/team_ranking/j1001/?year=100&data=kagi",
                   "/summary/team_ranking/j1002/?year=100&data=kagi"]),
    ("2025", "2025", ["/summary/team_ranking/j1/?year=2025&data=kagi"]),
    ("2024", "2024", ["/summary/team_ranking/j1/?year=2024&data=kagi"]),
]
KEEP = ["節", "開催日", "相手", "スコア", "HA", "AGI", "KAGI", "チャンス構築率", "シュート", "シュート成功率", "保持率"]


def get(path):
    req = urllib.request.Request(BASE + path, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        body = r.read().decode("utf-8", "replace")
    time.sleep(2)
    return body


class Rows(HTMLParser):
    """ページ内の全 <tr> を、セルの文字列リストとして集める。"""

    def __init__(self):
        super().__init__()
        self.rows, self.row, self.cell, self.in_cell = [], None, [], False

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.in_cell, self.cell = True, []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.row is not None and self.in_cell:
            self.row.append(re.sub(r"\s+", " ", "".join(self.cell)).strip())
            self.in_cell = False
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None

    def handle_data(self, d):
        if self.in_cell:
            self.cell.append(d)


def team_slugs(paths):
    slugs = []
    for p in paths:
        for s in re.findall(r'href="/([a-z0-9\-]{2,5})/(?:\?year=\d+)?"', get(p)):
            if s not in slugs and s not in ("summary", "column", "pages", "japan"):
                slugs.append(s)
    return slugs


def match_rows(slug, year):
    page = get(f"/{slug}/match/" + (f"?year={year}" if year else ""))
    p = Rows()
    p.feed(page)
    out = []
    for r in p.rows:
        # 試合の行: 21列前後、先頭が節番号、5列目がスコア（例 2-1）
        if len(r) >= 15 and r[0].isdigit() and re.fullmatch(r"\d+-\d+", r[4] or ""):
            out.append({"節": r[0], "開催日": r[1], "相手": r[3], "スコア": r[4], "HA": r[5],
                        "AGI": r[9], "KAGI": r[10], "チャンス構築率": r[11], "シュート": r[12],
                        "シュート成功率": r[13], "保持率": r[14]})
    return out


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    old = []
    if OUT.exists():
        old = list(csv.DictReader(open(OUT, encoding="utf-8")))
    todo = SEASONS if not old else SEASONS[:1]
    keep_old = [r for r in old if r["シーズン"] not in {s for s, _, _ in todo}]
    rows, log = [], []
    for season, year, summary in todo:
        try:
            slugs = team_slugs(summary)
        except Exception as e:  # noqa
            log.append(f"{season}: チーム一覧の取得に失敗 {e}")
            continue
        for slug in slugs:
            try:
                got = match_rows(slug, year)
                rows += [dict(シーズン=season, チーム=slug, **r) for r in got]
                log.append(f"{season} {slug}: {len(got)}試合")
            except Exception as e:  # noqa
                log.append(f"{season} {slug}: 失敗 {e}")
    if not rows:
        print("Football LAB: 取得0件（何も変更しません）", *log[:5], sep="\n ")
        return
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["シーズン", "チーム"] + KEEP)
        w.writeheader()
        w.writerows(keep_old + rows)
    (OUT.parent / "fl_log.txt").write_text("\n".join(log), encoding="utf-8")
    print(f"Football LAB: {len(rows)}行を保存（{len(log)}ページ）")


if __name__ == "__main__":
    main()
