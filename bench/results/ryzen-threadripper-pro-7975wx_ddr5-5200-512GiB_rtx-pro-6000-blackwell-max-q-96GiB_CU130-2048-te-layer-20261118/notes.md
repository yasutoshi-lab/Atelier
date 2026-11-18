# 所見（MiniMax-H3-Image の 2048² と te-layer、RTX PRO 6000 Blackwell Max-Q 96 GiB・RAM 512 GiB、2026-11-18）

#95 の残り（2048² の生成と、te-layer の RAM の係数）を測った。組は `--try` で指定した 8 組（none 2 組・te-layer 6 組）。条件は
[残層なしの記録](../ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-20261118/notes.md)と同じ
（6 ステップ・CFG なし、乱数は CPU）で、2048×2048 の条件（`t2i_2048`）を足した。GPU は 2 枚のうち 1 枚。TE の残層は読んでいない。

- メモリ上限は 48G（MemoryHigh 47G）。TE Q8_0 の te-layer の 2 組はこの上限で止まったので、上限 80G で測り直した
  （[上限 80G の記録](../ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU130-te-layer-80G-20261118/notes.md)）
- `plan.json`・`result.json` の見積もりは、測ったときの係数（te-layer は直す前の仮の値）のまま

## まとめ

- **2048² は 1024² と同じ計算。** 2048² の 1 枚は 5.4〜5.8 秒で、1024²（5.2〜5.7 秒）とほぼ同じ。2048² の画像を 1024² に縮めると、
  同じ組・同じプロンプト・シードの 1024² の画像と画素まで一致した（DiT Q8_0 × TE Q8_0・none、DiT IQ3_S × TE IQ3_S・none、
  DiT Q6_K × TE Q6_K・te-layer の 3 組、各 8 枚。縮小は LANCZOS）。H3 は既定で 2048² 以上のキャンバスで作ってから縮めるので、
  1024² を頼んでも 2048² の計算をしている。VRAM・RAM のピークも 1024² と同じ
- **te-layer は none とほぼ同じ速さ。** 文字からの生成で 1 枚 5.5〜5.7 秒、参考画像 1 枚で 8.9〜9.1 秒（none は 5.2〜5.6 秒、8.8〜9.0 秒）。
  TE は 1 枚に 1 回しか使わないので、層を CPU から送っても遅くならない
- **te-layer のロード時の RAM は、TE と DiT の両方の大きさに比例した。** ピークは、基準の 8 GiB・TE・DiT の GGUF の大きさの和より
  −1.3〜5.0 GiB 多かった。生成中は DiT の分が無くなり、8 GiB＋TE＋2〜7 GiB に戻る。ロード中に DiT も一度 RAM を通ってから GPU に移ると見ている（推測）。
  見積もり（直す前の仮の値は 8 GiB＋TE＋2.5 GiB）は、どの組も実測を下回った。係数は「8 GiB＋TE＋DiT＋5.5 GiB」に直した（`scripts/autoconfig.py`）
- **none の RAM は、これまでの記録と同じ範囲。** ロード時は 5.6〜8.1 GiB（直した見積もりは 10.0 GiB）

## te-layer の RAM

| DiT × TE | ロード時のピーク | 生成中 | 直す前の見積もり | 直した見積もり | VRAM ピーク | 結果 |
|---|---:|---:|---:|---:|---:|---|
| BF16 × Q8_0 | 47.8 GiB（上限）／68.8 GiB（上限 80G） | 30.2 GiB | 35.0 GiB | 75.6 GiB | 45,627 MiB | 上限 48G では起動しない |
| Q8_0 × Q8_0 | 47.8 GiB（上限）／51.3 GiB（上限 80G） | 30.1 GiB | 35.0 GiB | 58.1 GiB | 27,843 MiB | 上限 48G では起動しない |
| Q6_K × Q6_K | 45.8 GiB | 31.4 GiB | 29.4 GiB | 48.0 GiB | 23,029 MiB | 起動した |
| Q4_K_M × Q4_K_M | 37.2 GiB | 27.1 GiB | 24.5 GiB | 39.3 GiB | 18,983 MiB | 起動した |
| IQ3_S × IQ3_S | 31.4 GiB | 25.6 GiB | 20.7 GiB | 32.0 GiB | 14,975 MiB | 起動した |
| IQ2_XS × IQ2_XS | 22.9 GiB | 20.7 GiB | 17.6 GiB | 26.2 GiB | 12,197 MiB | 起動した |

（RAM はユニット内の anon＋shmem。ロード時のピークの「上限」は、MemoryHigh 47G に当たって止まった値）

- DiT Q6_K × TE Q6_K は、ロード時のピークが MemoryHigh（47G）の手前の 45.8 GiB だった。直した見積もり（48.0 GiB）だと、この上限の accuracy の予算（43.2 GiB）には収まらない
- 生成中の RAM は、TE の大きさでほぼ決まる（DiT は GPU にある）
