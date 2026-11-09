# ryzen-threadripper-pro-7975wx_ddr5-5200-512GiB_rtx-pro-6000-blackwell-max-q-96GiB_CU129（2026-11-09）の所見

数値は [summary.md](summary.md)、生データは [result.json](result.json)。端末は RTX PRO 6000 Blackwell Max-Q 96 GB（2 枚のうち 0 番の 1 枚）・
Threadripper PRO 7975WX・DDR5-5200 512 GiB。ドライバ 575（CUDA 12.9）・`cu129` ビルド。

## 結論

- **text-to-image は 1 枚 2.7〜3.3 秒、参考画像 1 枚は 3.6〜4.1 秒。** RTX 3060 の端末（26.2 秒・32.6 秒）の 9〜10 倍速い。
  完全精度（公式の BF16）3 組と GGUF 15 組の計 18 組すべてで、失敗は 0 件
- **完全精度（BF16）が最も速い。** オフロードなしで、BF16 が 2.70 秒、Q8_0 が 2.88 秒、Q4_0 が 2.94 秒、K 系（Q6_K・Q5_K_M・Q4_K_M）が 3.01〜3.02 秒。
  GGUF は計算の前に重みを戻す手間がかかるぶん遅く、K 系はその手間が大きい。VRAM が足りる端末では、量子化しても速くならない
- **最速はオフロードなし（none）。** te-layer・full-layer は 1 枚あたり 0.2〜0.3 秒（約 8〜12%）遅いだけ。差のほとんどは text encoder の転送で、
  DiT の転送（full-layer）が足す時間は 0.06 秒以下（PCIe Gen5 x16）
- **完全精度との差（text-to-image）は、Q8_0 が PSNR 35.4 dB・SSIM 0.976、Q6_K が 32.7 dB・0.967、Q5_K_M が 27.9 dB・0.935、
  Q4_K_M が 24.7 dB・0.907、Q4_0 が 23.1 dB・0.880。** 量子化を強めるほど離れる。参考画像ありでは、参考画像が構図を決めるので差は小さい
  （Q8_0 で 50.2 dB・0.997、Q4_0 で 36.5〜36.9 dB・0.984）
- **この端末の推奨は BF16（公式）・オフロードなし。** 最速で、完全精度そのもの。VRAM は 33.2 GiB（参考画像ありで 34.9 GiB）で、95.6 GiB の 4 割に収まり、
  RAM もほとんど使わない（2.1 GiB）

## 速さの内訳

| 構成 | text-to-image | 参考画像 1 枚 | 1 ステップ | VRAM | RAM |
|---|---:|---:|---:|---:|---:|
| BF16（公式）・none | 2.70 秒 | 3.56 秒 | 0.25 秒 | 33.2 GiB | 2.1 GiB |
| BF16（公式）・te-layer | 2.97 秒 | 3.77 秒 | 0.25 秒 | 20.3 GiB | 21.0 GiB |
| BF16（公式）・full-layer | 3.03 秒 | 3.83 秒 | 0.23 秒 | 8.2 GiB | 37.1 GiB |
| Q8_0・none | 2.88 秒 | 3.72 秒 | 0.27 秒 | 27.5 GiB | 2.1 GiB |
| Q8_0・te-layer | 3.12 秒 | 3.92 秒 | 0.27 秒 | 14.5 GiB | 21.4 GiB |
| Q8_0・full-layer | 3.16 秒 | 3.96 秒 | 0.26 秒 | 7.7 GiB | 29.1 GiB |

（VRAM・RAM は text-to-image のピーク）

- 1 ステップの時間はオフロード方式でほぼ変わらない。te-layer の遅れ（約 0.24〜0.27 秒）は、ノイズ除去の前に text encoder を層ごとに送る時間と考えられる（推測）
- サーバーのロードは 21〜38 秒、起動から 1 枚目が返るまで（初回レイテンシ）は 24〜41 秒。RTX 3060 の端末（109〜122 秒）の 3 分の 1 程度
- 1 枚の時間とエンジン内の時間の差は 0.07 秒前後で、HTTP と PNG の転送はほぼ効いていない

## 画質

- 完全精度（BF16）の text-to-image は、オフロードなし・te-layer・full-layer の 3 つが 1 ビットも違わない（8/8）。Q8_0 も同じ。
  参考画像ありでは、te-layer・full-layer がオフロードなしとわずかに違う（BF16 で PSNR 53.1 dB・SSIM 0.998。見た目では区別できない）
- **同じプロンプト・シードでも、RTX 3060 の端末とは別の画像になる**（老人の肖像は人物そのものが違う）。GPU が違うと計算の細部が変わるため。
  PSNR・SSIM は端末の中でだけ比べる

## 完全精度の測り方

公式の [`Qwen/Qwen-Image-2.1-Turbo`](https://huggingface.co/Qwen/Qwen-Image-2.1-Turbo)（リビジョン `fc13ba1`）の DiT（BF16、14.2 GB）を、
ベースモデルのパイプラインの DiT と差し替えて測った（text encoder・VAE・scheduler は GGUF と同じ）。Q8_0 で VRAM 不足が無かったので測った。

## この端末で直したこと

この端末で初めて GGUF を測ったときに、2 つの問題が出た（どちらも PR #37 で直した）。

- **サーバーが最初の生成で落ちた**（終了コード -4・-11）。Triton が Blackwell 向けに使う `ptxas-blackwell` が CUDA 13.1 版で、
  ドライバ 575（CUDA 12.9）では作ったカーネルを読み込めなかった。`serve.sh` が `.venv` の CUDA 12.9 版の `ptxas` を使わせるようにした
- **sudo が無いので、ユーザーの systemd のスコープでメモリ上限を付けようとしたが、スコープを作れなかった**（Permission denied）。
  ユーザーの一時的なサービス（`systemd-run --user --wait --pipe`）に変えた
