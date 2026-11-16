"""repeat_ref.py の結果から、旧と新の編集の秒数の差が有意かを出す。

使い方: repeat_stats.py <出力先>/<組>  （old-*.json・new-*.json を読む）

- 1 枚ごとの秒数を全部まとめた Welch の t 検定と Mann-Whitney の U 検定
- 起動ごとの平均（起動を 1 標本とする）の Welch の t 検定。起動し直すたびのばらつきを含めて比べる
- 旧と新の平均の差の 95% 信頼区間（1 枚ごとの秒数から、Welch の近似で）
"""

from __future__ import annotations

import json
import statistics as st
import sys
from pathlib import Path

from scipy import stats


def load(d: Path, prefix: str) -> list[dict]:
    return [json.loads(f.read_text()) for f in sorted(d.glob(f"{prefix}-*.json")) if not f.name.endswith("-state.json")]


def main() -> None:
    d = Path(sys.argv[1])
    runs = {k: [r for r in load(d, k) if r.get("times")] for k in ("old", "new")}
    print(f"## {d.name}\n")
    print("| 版 | 起動 | 枚数 | 平均（秒） | 標準偏差 | 最小 | 最大 | 最初の 1 枚 |")
    print("|---|---|---:|---:|---:|---:|---:|---:|")
    per_image, per_run = {}, {}
    for k, rs in runs.items():
        per_image[k], per_run[k] = [], []
        for r in rs:
            ts = [t["sec"] for t in r["times"]]
            per_image[k] += ts
            per_run[k].append(st.mean(ts))
            print(f"| {k} | {r['label']} | {len(ts)} | {st.mean(ts):.3f} | {st.stdev(ts):.3f} | {min(ts):.3f} | "
                  f"{max(ts):.3f} | {r.get('warmup_sec', '-')} |")
    o, n = per_image["old"], per_image["new"]
    if not o or not n:
        print("\n旧か新の結果がありません")
        return
    mo, mn = st.mean(o), st.mean(n)
    t1 = stats.ttest_ind(n, o, equal_var=False)
    u = stats.mannwhitneyu(n, o, alternative="two-sided")
    ro, rn = per_run["old"], per_run["new"]
    t2 = stats.ttest_ind(rn, ro, equal_var=False) if len(ro) > 1 and len(rn) > 1 else None
    se = (st.variance(n) / len(n) + st.variance(o) / len(o)) ** 0.5
    df = t1.df if hasattr(t1, "df") else len(n) + len(o) - 2
    q = stats.t.ppf(0.975, df)
    print(f"\n- 1 枚ごと: 旧 {mo:.3f} 秒（{len(o)} 枚）→ 新 {mn:.3f} 秒（{len(n)} 枚）、差 {mn - mo:+.3f} 秒（{(mn / mo - 1) * 100:+.1f}%）、"
          f"95% 信頼区間 {mn - mo - q * se:+.3f}〜{mn - mo + q * se:+.3f} 秒")
    print(f"- Welch の t 検定（1 枚ごと）: t = {t1.statistic:.2f}, p = {t1.pvalue:.2e}")
    print(f"- Mann-Whitney の U 検定（1 枚ごと）: p = {u.pvalue:.2e}")
    if t2 is not None:
        print(f"- 起動ごとの平均: 旧 {', '.join(f'{x:.3f}' for x in ro)} / 新 {', '.join(f'{x:.3f}' for x in rn)}、"
              f"Welch の t 検定 t = {t2.statistic:.2f}, p = {t2.pvalue:.2e}")


if __name__ == "__main__":
    main()
