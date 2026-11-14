# 所見（RTX PRO 6000 Blackwell Max-Q 96 GiB・RAM 512 GiB、2026-11-14）

#106 の仕様で測った。GPU は 2 枚のうち 1 枚を使った。メモリ上限は 47G（MemoryHigh 46G）で、accuracy の RAM の予算は 43.2 GiB、balance は 28.2 GiB。
ドライバが CUDA 12.9 なので cu129 版で動かした。

## まとめ

- **失敗なし**: 28 組（集合の重なりを除く）、すべて生成できた。どの組もオフロードなし（none）で、VRAM のピークは最大 34.9 GiB（DiT BF16 × TE BF16、参考画像あり）
- **集合は accuracy と balance で同じ**: オフロードなしでは RAM が 2.0〜3.8 GiB しか要らず、balance の予算（28.2 GiB）でも DiT BF16 × TE BF16 が収まる。どちらの基準の組も DiT BF16 × TE BF16（safetensors）
- **速さはほぼ同じ**: 文字からの生成は 1 枚 2.72〜3.06 秒、参考画像ありは 3.55〜4.33 秒。最速は DiT BF16 × TE BF16（2.72 秒・3.55 秒）で、
  GGUF の DiT は dequant の分だけ 1 枚 0.1〜0.3 秒遅い。この端末では量子化する利点が無く、BF16 × BF16 が速さ・画質とも最もよい
- **画質**: 文字からの生成の PSNR の実測 − 推定は −3.0〜+2.5 dB（平均 −0.2 dB）。DiT を IQ2 系にすると 18 dB 台に落ち、並べた画像でも色のくすみと粗さが目に見える。TE は IQ2 系でも 21 dB 前後
- **RAM・VRAM の見積もり**: オフロードなしの RAM の見積もり（一律 6.5 GiB）は実測（2.3〜3.8 GiB）より多い。VRAM の見積もりも実測より 3.5〜5.5 GiB 多く、どちらも安全側

## cu129 版での GGUF の計算

vllm-gguf-plugin 0.0.5 の CUDA 拡張は CUDA 13 向けで、cu129 版では読み込めない（`libcudart.so.13` が無い）。そのため GGUF の dequant はすべて Triton 版で計算している。
cu130 版の端末（CUDA カーネル）とは計算の経路が違う。

初回の計測では、DiT IQ4_XS・IQ3_XXS・IQ2_S・IQ2_XS × TE BF16（safetensors）の 4 組が、起動直後に落ちた。
Triton 版の IQ 系が `torch.compile` の中で表を作ろうとして落ちていた（#114）。#115 で直し、この 4 組だけ測り直した。
`summary.md` のリポジトリ（9160b13）は、測り直したときのもの。
