# 所見（RTX 3050 8 GiB・RAM 20 GiB、2026-11-15）

VRAM 8 GB・RAM 20 GB（16 GB＋4 GB）の端末。今の見積もりでは、どのモードの予算にも収まる組が無いので、
#128 の `--try` で IQ4_XS 以下の小さい組 13 組を「試し」として測った（予算外の試し測り）。
モデルは SSD（HF キャッシュ）に、ベンチで使う GGUF だけを置いて読んだ。
画質（PSNR）の基準は、動いた組のうち推定の画質が最も高い DiT IQ3_S × TE IQ3_S なので、ほかの端末とは PSNR の値をそのまま比べられない。

## メモリ上限

`bench/run.sh` の既定（MemoryMax = 空き − 4G）では MemoryHigh 13G・MemoryMax 14G になる。その上限で始めたところ、
1 組目（DiT IQ4_XS × TE IQ4_XS）は RAM が 13.6 GiB で MemoryHigh に張り付いた。スワップが 0 なので落ちずに足踏みし、
900 秒で打ち切られた（`outputs/bench/.../measure-limit13G.log`）。

「空き − 4G」は、デスクトップ（GNOME）が落ちないように取る余裕である。この端末はデスクトップの無いサーバーで、
ほかにメモリを使うサービス（ollama）も計測中は止めたので、`MEM_HIGH=16G MEM_MAX=17G` に上げて全組を測り直した。
OS には約 2.4 GB とスワップ 3 GB が残る。予算もこの上限（16G）を基準にしているので、
accuracy は RAM 14.7 GiB・balance は 9.6 GiB になる（③に DiT IQ2_XS × TE IQ2_XS が 1 組入ったのはこのため）。

## まとめ

- **動いた組**: 13 組のうち 11 組。DiT が IQ3_S 以下の組はすべて動き、132 枚すべて生成できた。
  オフロード方式はすべて full-layer で、VRAM のピークは 6.5 GiB（予算 7.8 GiB）
- **動かなかった組**: DiT IQ4_XS の 2 組。どちらもロード中に RAM が上限（16G）に達した
  - IQ4_XS × IQ4_XS: 16.3 GiB で張り付いて 900 秒で打ち切り（見積もり 19.0 GiB）
  - IQ4_XS × IQ2_XS: 16.0 GiB でサーバーが落ちた（見積もり 16.9 GiB）
- **速さはどの組も同じ**: 文字からの生成は 1 枚 35.7〜36.4 秒（1 ステップ約 3.4 秒）、参考画像ありは 46.9〜47.7 秒。
  DiT・TE とも CPU 側に置き、層ごとに GPU へ送るので、量子化の違いより PCIe（Gen3）と RAM（DDR4-2666）の速さで決まっていると見ている【推定】
- **画質**: 基準（IQ3_S × IQ3_S）との差は、文字からの生成で 18.5〜22.9 dB、参考画像ありで 20.6〜32.9 dB。
  DiT IQ3_S × TE IQ2_XS がいちばん近く（22.89 dB・32.94 dB）、DiT を IQ2 系にすると 18.5〜20.3 dB に下がる。
  ほかの端末と同じく、4bit 以下では TE より DiT の量子化が画質に効く
- **この端末で使うなら**: DiT IQ3_S × TE IQ2_XS（RAM 14.6 GiB）か、より余裕のある DiT IQ3_XXS × TE IQ2_XS（14.2 GiB）。
  速さは同じなので、RAM に収まる範囲で DiT の精度が高い組がよい

## RAM の見積もり

| 組 | 実測（ピーク） | 見積もり | 差 |
|---|---:|---:|---:|
| IQ3_S × IQ3_S | 15.7 GiB | 16.1 GiB | −0.4 |
| IQ3_S × IQ2_XS | 14.6 GiB | 15.1 GiB | −0.5 |
| IQ3_XXS × IQ3_XXS | 15.4 GiB | 15.3 GiB | **+0.1** |
| IQ3_XXS × IQ2_XS | 14.2 GiB | 14.7 GiB | −0.5 |
| IQ2_S × IQ2_S | 13.2 GiB | 15.1 GiB | −1.9 |
| IQ2_S × IQ2_XS | 14.3 GiB | 15.0 GiB | −0.7 |
| IQ2_XS × IQ4_XS | 14.7 GiB | 15.8 GiB | −1.1 |
| IQ2_XS × IQ3_S | 13.2 GiB | 14.6 GiB | −1.4 |
| IQ2_XS × IQ3_XXS | 12.9 GiB | 14.3 GiB | −1.4 |
| IQ2_XS × IQ2_S | 10.7 GiB | 13.9 GiB | −3.2 |
| IQ2_XS × IQ2_XS | 12.2 GiB | 13.7 GiB | −1.6 |

見積もりはおおむね安全側で、上回ったのは IQ3_XXS × IQ3_XXS の +0.1 GiB だけ。
ただ、IQ2_XS × IQ2_S（10.7 GiB）が IQ2_XS × IQ2_XS（12.2 GiB）より少ないなど、組の大きさの順に並ばない。
上限の近くでは、ページキャッシュの回収などで値が 1〜2 GiB 揺れていると見ている【推定】。

## setup.sh の選び方との関係

この端末で setup.sh を `scripts/run_job.sh` から起動すると（MemoryMax 48G は物理メモリより大きいので、予算の基準は総容量 19.4 GiB）、
accuracy は DiT Q5_K_M × TE IQ3_S・full-layer（見積もり 17.4 GiB）を選び、balance は収まる組が無くて止まる。
自動では IQ3・IQ2 系を選ばない（`AUTO_EXCLUDE`）ので、この端末で動いた組はどれも自動では選ばれない。
DiT IQ4_XS が上限 16G で動かなかったことからすると、Q5_K_M の組は、ほかに何も動いていなくても RAM がぎりぎりか足りないと見ている【推定】。
RAM が 20 GB 前後の端末で、自動で IQ3 系を選ぶようにするかは、別に検討したい。

## 環境

- 計測中は ollama.service を止めた（測り終えて起動し直した）
- `env.json` の PCIe は最大の x16 だが、`nvidia-smi` で見た今のリンク幅は x8（Gen3）
- モデルは、SSD（ルート、128 GB）に IQ4_XS 以下の DiT・TE 各 5 つと、TE のビジョン部・VAE・ベースモデルの設定類を置いた。
  リポジトリ全体（rev 90c6664、28 ファイル）は 500 GB の HDD に置いた
