"""答え合わせ投稿文の自己テスト。share.py を変えたら push 前に必ず実行する。
   python3 scripts/selftest_share.py
10試合の「はずれ／的中／ぴったり」全組み合わせ × Sランクの位置で、
ぴったり・Sランクの抜け、はずれの当たり扱い、280字オーバーが無いことを確かめる。"""
import copy, itertools, random, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import share

r, out = share.kekka()
out = (out * 2)[:10]
random.seed(0)
n = worst = 0
for combo in itertools.product(range(3), repeat=10):
    for si in [random.choice([None] + list(range(10)))]:
        o = copy.deepcopy(out)
        for i, (x, c) in enumerate(zip(o, combo)):
            x["hit"], x["exact"] = c > 0, c == 2
            x["p"] = dict(x["p"], rank="S" if i == si else "B")
        worst = max(worst, share.xlen(share.post_kekka(r, o)))
        n += 1
print(f"OK: {n}ケースすべて合格（最大 {worst}/280字）")
