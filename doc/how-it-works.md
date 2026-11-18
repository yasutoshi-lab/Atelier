# 仕組み

## 部品と置き場所

Qwen-Image-2.1 は 3 つの部品でできている。プロンプトを数値表現に変える text encoder（Qwen3-VL 8B）、
その表現を手がかりにノイズから画像を作り出す本体（DiT。Diffusion Transformer の略）、できた結果を画像に戻す VAE だ。
Turbo 版は、重み（DiT・text encoder・VAE）をすべて GGUF のリポジトリ `yasutoshi-lab/Qwen-Image-2.1-Turbo-GGUF` から読む。
ベースモデル `Qwen/Qwen-Image-2.1` から読むのは設定類（tokenizer などの processor・scheduler・各 config。約 16 MB）だけで、
`download.sh` はベースモデルの重みを取得しない。`serve.sh`・`generate.py` は、ベースモデルの設定類と GGUF のリポジトリの `vae/` を
並べたディレクトリ（`outputs/pipelines/turbo/`。中身はシンボリックリンク）を vLLM-Omni に渡す（`autoconfig.pipeline_dir`）。
UC 版は配布元に text encoder と VAE が無いので、どちらもベースモデルから読む。

| 部品 | 取得元 | サイズ |
|---|---|---:|
| DiT | 既定は `yasutoshi-lab/Qwen-Image-2.1-Turbo-GGUF` のリビジョン `90c6664` の `transformer/DiT-*.gguf`（Turbo 版、本プロジェクトで量子化）。`QWEN_MODEL=uc` で `abenzerps/Qwen-Image-2.1-Uncensored-Quantized` のリビジョン `7959e65`（UC 版）。量子化は自動選択 | 2.3〜14.2 GB |
| text encoder | Turbo 版は `yasutoshi-lab/Qwen-Image-2.1-Turbo-GGUF` の `text_encoder/TE-*.gguf`（言語側。BF16 も GGUF）と `text_encoder/mmproj-F16.gguf`（ビジョン部）。設定は `Qwen/Qwen-Image-2.1` の `text_encoder/config.json`。UC 版は `Qwen/Qwen-Image-2.1` の `text_encoder/`（BF16） | GGUF 2.7〜16.4 GB＋mmproj 1.16 GB（UC 版 17.5 GB） |
| VAE | Turbo 版は `yasutoshi-lab/Qwen-Image-2.1-Turbo-GGUF` の `vae/`（BF16）。UC 版は `Qwen/Qwen-Image-2.1` の `vae/`（F32。読み込むと BF16 になり、Turbo 版の GGUF のリポジトリのものと同じ値） | 0.68 GB（UC 版 1.35 GB） |

## モデル種別

`--model-type`（環境変数 `ATELIER_MODEL_TYPE`）で、動かすモデルの種別を選ぶ（#136）。見積もりに使う部品の大きさと係数、画質の表、
ベースモデルは種別ごとに持つ（`scripts/autoconfig.py` の `ModelType`）。

| モデル種別 | モデル | 版（`--model`） | GGUF | ベースモデル（設定類） |
|---|---|---|---|---|
| `qwen`（既定） | Qwen-Image-2.1 | `turbo`（既定）・`uc`（`QWEN_MODEL=uc`） | `yasutoshi-lab/Qwen-Image-2.1-Turbo-GGUF`@`90c6664` | `Qwen/Qwen-Image-2.1` |
| `minimax` | MiniMax-H3-Image | `h3` | `yasutoshi-lab/MiniMax-H3-Image-GGUF`@`2d29043`（#89・#153） | `MiniMaxAI/MiniMax-H3-Image`@`5f90473` |

- `QWEN_MODEL` は `qwen` の版にだけ効く。`minimax` のときは無視する
- MiniMax-H3-Image の text encoder は Qwen3-VL-32B を 50 層で切ったもの（BF16 で 51.9 GB）で、DiT は 50 層（BF16 で 40.3 GB）。
  部品の大きさは、公開している GGUF のテンソル一覧から数えた。DiT の層は大きさが 2 倍ほどばらつくので、full-layer で GPU に置く 2 層分は
  大きい層で見積もる
- MiniMax-H3-Image の full-layer の RAM は、RTX 3060 12GB・RAM 48GB の実測に合わせた（#95）。ロード時のピークが積み上げより 3.0〜5.3 GiB 多く、
  DiT・TE の大きさに比例しなかったので、最大の差を切り上げて固定の補正にした。VRAM の見積もりは実測より 1.8〜2.3 GiB 多い（安全側なので据え置き）。
  none の RAM は、RTX PRO 6000 96GB の実測（26 組）に合わせた。ロード時のピークは 5.6〜9.5 GiB で、9 組が基準の 8 GiB を超えた。
  これも DiT・TE の大きさに比例しなかったので、2 GiB の固定の補正を足した（見積もりは 10 GiB）。
  te-layer の RAM も、RTX PRO 6000 96GB の実測（DiT × TE が IQ2_XS × IQ2_XS〜BF16 × Q8_0 の 6 組）に合わせた。ロード時のピークは、
  基準の 8 GiB・TE・DiT の GGUF の大きさの和より −1.3〜5.0 GiB 多かった（生成中は DiT の分が無くなる。ロード中に DiT も一度 RAM を通ると見ている。推測）。
  見積もりは「8 GiB＋TE＋DiT＋5.5 GiB」にした。TE Q8_0 の組は、上限 48G では起動しなかった（上限 80G では起動し、ピークは 51.3〜68.8 GiB）。
  VRAM の作業領域は、まだ測っていない仮の値（Qwen-Image-2.1 の実測の値）
- この係数では、RAM 48GB の端末は accuracy でしか MiniMax-H3-Image を動かせない（balance の予算 28.1 GiB に、いちばん小さい組も収まらない）
- 画質の表は、#89 の sd.cpp での評価（DiT・TE とも BF16 の画像を基準にした PSNR）。同じ量子化のペアの実測との差は −1.8〜+2.1 dB で、順位は同じ
- MiniMax-H3-Image の説明文・翻訳は、text encoder の残層（`text_encoder_tail/`）を読んだときだけ使える（[下](#minimax-h3-image-の説明文翻訳te-の残層)、#153）。
  残層は CPU に置くので、その大きさ（Q4_K_M で 4.2 GB、IQ3_S で 2.9 GB）＋1 GiB を RAM の見積もりに足し、足しても `--mode` の予算に収まる組だけ読む。
  1 GiB は、RTX 3060 12GB・RAM 48GB で IQ3_S の残層（2.74 GiB）を足したときに、RAM のピークが 3.1〜3.7 GiB 増えた差の最大を切り上げたもの
  （[残層ありの記録](../bench/results/i5-11400f_ddr4-3200-48GiB_rtx3060-12GiB_CU130-tail-20261118/notes.md)）。
  収まらない組と `ATELIER_H3_TEXT=0` のときは読まない（画像の生成の組の選び方は変わらない）。RAM 48GB の端末の accuracy は DiT Q6_K × TE IQ3_S を選び、
  残層を足すと収まらない（見積もり 45.9 GiB、実測でもロード中に上限 43G に当たって終了した）ので、説明文・翻訳は使えない
- MiniMax-H3-Image の DiT・TE は、プラグインが GGUF から読む（[下](#minimax-h3-image-の-gguf-を読むところ)、#91）。`serve.sh` は、Qwen-Image-2.1 だけの指定
  （VAE のタイル分割・プレフィックスの KV キャッシュの型）を付けずに起動する（#92）
- 起動したモデル種別は `logs/server.json` の `model_type` に書き、Web アプリの Backend がそれを読んで、受け付ける値と vLLM に送る値を切り替える
  （[使い方](usage.md#minimax-h3-image-を動かしているとき)。#92）

## GGUF の取得元（リビジョン固定）

GGUF の配布元 `abenzerps/Qwen-Image-2.1-Uncensored-Quantized` は、2026-11-04 に `abenzerps/Qwen-Image-2.1-Turbo-Quantized` へ改名され、
`main` の中身も別モデル（Turbo 版）に差し替わった。このリポジトリが使う `qwen-image-2.1-UC-*.gguf` は、旧リビジョン
`7959e658915f52274897fb573ffeda49de8dc16b` にだけ残っている（#5）。そこで次のようにしている。

- `download.sh` は `--revision` でこのコミットに固定して取得し、`SHA256SUMS` と照合する（リビジョンは `autoconfig.MODELS` の `revision`）
- `serve.sh`・`generate.py` は、GGUF を `repo/file.gguf` ではなくキャッシュ内のパス
  （`~/.cache/huggingface/hub/models--abenzerps--Qwen-Image-2.1-Uncensored-Quantized/snapshots/7959e65…/`）で渡す。
  `repo/file.gguf` の形では起動のたびに Hub の `main` を見にいき、404 で失敗するうえ、キャッシュの `refs/main` が書き換わって
  取得済みのファイルをオフラインで参照できなくなる（#6）。パスで渡せば Hub へは問い合わせない
- `serve.sh`・`generate.py`・Web UI は、取得済みの量子化の中からだけ選ぶ。未取得の量子化を指定すると、取得方法を出して止まる

配布元がこのコミットを消すと、新しく取得できなくなる。

2026-11-08 から、既定のモデルを Turbo 版（`abenzerps/Qwen-Image-2.1-Turbo-Quantized` のリビジョン `24d33ddeffd21374e8b04a84f93eb73a645fc74e`）にした。
8 ステップ・CFG 1.0 で仕上がり、UC 版の 50 ステップ・CFG 4.0 より 1 枚の時間がずっと短い（[比較](turbo-compare.md)）。
Turbo 版も同じ理由でリビジョンに固定し、キャッシュ内のパスで渡す。Turbo 版の GGUF は BF16 が配布されていないので、量子化は Q8_0〜Q4_0 の 5 種類。
UC 版は `QWEN_MODEL=uc` を付けてサーバーを起動すれば使える。この節より後の実測は、断りが無いかぎり UC 版の値。

2026-11-12 から、Turbo 版の GGUF の取得元を、本プロジェクトで公式の Qwen/Qwen-Image-2.1-Turbo を量子化した
`yasutoshi-lab/Qwen-Image-2.1-Turbo-GGUF`（リビジョン `90c6664022357237469142d755036250cfa9a81e`）に替えた（#81）。
量子化は BF16・Q8_0・Q6_K・Q5_K_M・Q4_K_M・IQ4_XS・IQ3_S・IQ3_XXS・IQ2_S・IQ2_XS の 10 種類（Q4_0 は無い）。
IQ3_S 以下は画質が大きく落ちるので、ほかに予算に収まる組が無いときだけ自動で選ぶ（#131。`QWEN_QUANT` でも指定できる）。
text encoder の GGUF も同じリポジトリにあり、自動選択の候補になる（`QWEN_TE_QUANT` で固定もできる）。測った結果は [自作 GGUF の量子化と計測](quant-gguf.md)。
abenzerps 版で取得済みの Turbo 版の GGUF は使われなくなるので、`scripts/download.sh` で取り直す。

## 量子化とオフロード方式の自動選択

`scripts/autoconfig.py` が端末の CPU・RAM・VRAM を検出し、DiT の量子化・text encoder（TE）の量子化・オフロード方式の
全組み合わせについて、必要な VRAM と RAM を見積もる。`--mode`（`./setup.sh --mode`、環境変数 `QWEN_MODE`）の予算に収まるものの中から、
画質のもっとも高いものを選ぶ（2026-11-13 から。#103）。

| モード | RAM の予算 | VRAM の予算 | ねらい |
|---|---|---|---|
| `accuracy` | 総容量の 92%（総容量 − 3 GiB のほうが小さければそちら） | 総容量の 97% | 生成品質を重視する。端末の資源をほぼすべて使う |
| `balance`（既定） | 総容量の 60%（同上） | 総容量の 97% | RAM の消費を抑え、ほかの作業もできるようにする |

- RAM の予算は総容量の割合で決める。ただし総容量が基準のときは、OS とほかのプロセスの分として 3 GiB（`RAM_OS_RESERVE`）を必ず残す（#131）。
  RAM が 20 GB 前後の端末では、92% だと残りが 1.5 GiB ほどしかなく、見積もりが収まってもロードできなかったため。`scripts/run_job.sh`・`scripts/service.sh` のメモリ上限（cgroup の MemoryHigh・MemoryMax）の中で動かすときは、
  上限が総容量の代わりになる（MemoryHigh・MemoryMax の小さいほう。例: run_job.sh の既定 MemoryHigh=44G・balance なら RAM の予算は 26.4 GiB）。
  上限が基準のときは、上限の外に OS の分が残るので 3 GiB は引かない。上限が物理メモリより大きいときは、総容量が基準になる
- 画質は、[自作 GGUF の量子化と計測](quant-gguf.md) の①（DiT を Q8_0 に固定）と②（TE を Q8_0 に固定）の生成の PSNR から、
  DiT と TE の誤差（MSE）を足し合わせて推定する。③（同じ量子化の組）の実測より 0〜1.4 dB 低めに出る
- 並べる順は、段 A（DiT が Q6_K 以上・TE が IQ4_XS 以上）→ 段 B（それ以外）→ 推定の画質 → 速いオフロード方式（none > te-layer > full-layer）。
  メモリを減らすときは TE を先に削り、DiT は Q6_K 以上に残す。IQ3 以下では DiT 側の画質の低下が大きく、参考画像の編集ではどの量子化でも DiT 側の低下が大きいため
- DiT の IQ3_S 以下は、ほかに予算に収まる組が無いときだけ自動で選ぶ（そのときは表示に注意書きを出す。#131）。TE の IQ3_XXS 以下は自動では選ばない
  （どちらも `QWEN_QUANT`・`QWEN_TE_QUANT` で指定すれば使える）
- `QWEN_QUANT`（DiT）・`QWEN_TE_QUANT`（TE。`BF16` も GGUF。旧名の `BF16-safetensors` も GGUF の `BF16` として扱う）・`QWEN_OFFLOAD` で固定すると、固定していない部分だけを選ぶ
- **予算に収まる組み合わせが無いとき（固定した組み合わせが収まらないときも）は、エラーで止まる。**
- **ロードに失敗したときは、1 段下の組で 1 度だけ起動し直す（`setup.sh`。#104）。** 失敗は、受付できるようになる前にサーバーが終了したときと、
  `QWEN_LOAD_TIMEOUT` 秒（既定 600）待っても受付できないとき（メモリの上限に張り付いて足踏みしている場合など）。
  1 段下の組は、選ぶ順（上の並べ方）で次の組のうち、見積もりの RAM・VRAM がどちらも失敗した組以下で、少なくとも片方が少ないもの
  （例: BF16 × BF16 → Q8_0 × BF16、Q8_0 × Q8_0 → Q6_K × Q8_0）。固定した部分は固定したまま選び、すべて固定していれば切り替えない。
  未取得なら取得してから起動する（`--no-download` なら止まる）。それも失敗したら止まる。`QWEN_FALLBACK=0` なら切り替えずに止まる
- `setup.sh` は選んだ構成を 3 秒間表示してから、取得と起動に進む
- `download.sh`・`serve.sh`・`generate.py` はどれもこの選択に従う。`setup.sh` は `--mode` を `QWEN_MODE` で渡すので、3 つが同じ組み合わせを選ぶ。
  `serve.sh`・`generate.py`（`--local`）は、取得済みの GGUF だけを候補にする

机上の選択結果（Turbo 版、端末の容量だけで計算したもの。メモリ上限の外で動かした場合）:

| 端末 | balance | accuracy |
|---|---|---|
| VRAM 8 GB・RAM 20 GiB（OS から 19.4 GiB） | 収まる組なし | IQ3_S × IQ3_S・full-layer（RAM 16.1 GiB。IQ3 系しか収まらない） |
| VRAM 8 GB・RAM 32 GiB | Q6_K × IQ3_S・full-layer（RAM 18.7 GiB） | Q8_0 × Q8_0・full-layer（RAM 25.0 GiB） |
| VRAM 12 GB・RAM 48 GiB | Q8_0 × Q8_0・full-layer（RAM 25.0 GiB） | BF16 × BF16・full-layer（RAM 39.1 GiB） |
| VRAM 16 GB・RAM 64 GiB | Q8_0 × BF16・full-layer（RAM 33.0 GiB） | BF16 × BF16・full-layer（RAM 39.1 GiB） |
| VRAM 48 GB・RAM 128 GiB | BF16 × BF16・none（RAM 6.5 GiB） | BF16 × BF16・none（RAM 6.5 GiB） |

（DiT × TE。）BF16 × BF16 はロードに 7 分ほどかかる（RTX 3060 12 GB で 433 秒。Q8_0 × Q8_0 は 75 秒）。
full-layer では生成の時間は量子化でほぼ変わらない（[計測](quant-gguf.md)）。

この環境で起動できない量子化は `autoconfig.UNSUPPORTED` に書けば候補から外れる（いまは空）。

```
$ python3 scripts/autoconfig.py
CPU : Intel(R) Core(TM) i9-14900HX（32 スレッド, x86_64）
RAM : 62.5 GiB
GPU : NVIDIA GeForce RTX 4090 Laptop GPU（VRAM 16.0 GiB, compute capability 8.9）
モデル: Turbo 版（yasutoshi-lab/Qwen-Image-2.1-Turbo-GGUF@90c6664、既定 8 ステップ・CFG 1.0）
モード: balance（予算 RAM 37.5 GiB（総容量 62.5 GiB の 60%）・VRAM 15.5 GiB（総容量 16.0 GiB の 97%））

画質の高い順（予算に収まるもの。上位 8 件）
DiT     TE                オフロード       段       画質    VRAM 見積     RAM 見積  取得済  判定
Q8_0    BF16              full-layer  A     38.3    7.3 GiB   33.0 GiB    ○     選択
Q6_K    BF16              full-layer  A     35.7    7.2 GiB   32.1 GiB    -     収まる
BF16    Q8_0              full-layer  A     34.9    7.7 GiB   31.1 GiB    ○     収まる
Q8_0    Q8_0              full-layer  A     33.3    7.3 GiB   25.0 GiB    ○     収まる
...
→ DiT Q8_0 × TE BF16・full-layer（VRAM 7.3 GiB・RAM 33.0 GiB）
```

オフロード方式は 3 種類ある。`none` はすべての部品を GPU に置く。`te-layer` は text encoder の層を CPU メモリに置き、
推論のたびに 1 層ずつ GPU へ転送する（DiT と VAE は GPU に常駐）。text encoder が動くのは 1 枚につき 1 回なので、
転送のぶん遅くなるのはその 1 回だけだ。`full-layer` は DiT の 32 層も同じように 1 層ずつ送る。DiT はステップごとに全層を通るので
転送が毎ステップ入り、1024×1024・50 ステップでは te-layer の約 1.8 倍の時間がかかる。そのかわり VRAM は 6.4 GB で足りる。

見積もりの係数は、RTX 4090 Laptop（VRAM 16 GB・RAM 64 GB）で Q8_0・te-layer・1024×1024・CFG ありを測った値と、
[自作 GGUF の量子化と計測](quant-gguf.md) の full-layer の 28 構成の RAM のピークから決めている。RAM は量子化の大きさどおりには減らないので、
①②の実測から部品ごとの RAM を逆算し、ファイルの大きさからの値と比べて大きいほうを使う。見積もりから外れやすい点もある。

- VRAM の作業領域（約 2.8 GiB）は 1024×1024 の値で、それより大きい画像では足りなくなる可能性がある【推定】
- RAM は te-layer（プロセスと共有メモリで 20.4 GiB）と full-layer（29.8 GiB）で実測した。`none` の RAM は推定
- te-layer の RAM は、組によって積み上げより最大 2.3 GiB 多くなる（[#106 のベンチ](benchmarks.md)の 9 組。DiT の大きさとは比例しない）。
  この分を見込んで 2.5 GiB 足す（#108）
- full-layer の VRAM は、te-layer の作業領域を流用した式で見積もるので、実測（6,561 MiB）より約 1.4 GiB 大きく出る
- 参考画像の作業領域（6 GiB）は、`none`・`te-layer` の VRAM にだけ足す。VRAM 16 GB の te-layer では参考画像あり・CFG 4.0 が Q4_K_M でも VRAM 不足になったため
  （[量子化を強めれば te-layer で使えるか](#量子化を強めれば-te-layer-で使えるか)）。full-layer は 12 GB でも参考画像ありの編集が通った
- 8 GB の GPU そのもの、`none` は試していない
- 実機（RTX 4090 Laptop）で動かした組み合わせは次のとおり。1024×1024・50 ステップで測ったのは Q8_0 と Q4_K_M・te-layer だけで、
  ほかは 512×512・8 ステップで 1 枚生成しただけ

  | 量子化 | te-layer | full-layer |
  |---|---|---|
  | BF16 | - | ○ |
  | Q8_0 | ○（1024×1024・50 ステップで 83〜123 秒、VRAM ピーク 14,077 MiB） | ○ |
  | Q6_K | ○ | - |
  | Q5_K_M | ○ | ○ |
  | Q4_K_M | ○（1024×1024・50 ステップで 110 秒、VRAM ピーク 11,343 MiB） | ○ |
  | Q4_0 | ○ | - |

VRAM が 8 GB を切る端末では、収まる組み合わせが無いとして止まる。

## vLLM-Omni へのパッチ

vLLM-Omni（0.32.0。2026-11-16 からは MiniMax-H3-Image に対応した main の `fc308a7`。#90）は Qwen-Image-2.1 の GGUF にも、te-layer・full-layer の構成にも対応していない。
`fc308a7` でも下の 9 点の状況は変わっておらず、パッチはどれもそのまま要る（パッチを当てる関数・クラスの名前と引数も変わっていない）。最初は vLLM-Omni 標準の、部品を丸ごと入れ替える
オフロードを試したが、初期化の途中で GPU の 15.5 GB を使い切って止まった。`plugin/qwen21_gguf_patch` はそこを補う（vllm-gguf-plugin の不具合・未対応 3 点を含めて 8 点。ほかに、指定したときだけ働く 1 点）。
site-packages は書き換えず、`vllm.general_plugins` のエントリポイントとして全プロセスで読み込ませている。

- **初期化を CPU で行う。** 2.1 のパイプラインは、オフロードを指定しても text encoder と VAE を初期化の時点で GPU に載せるため、
  17.5 GB の text encoder でメモリ不足（OOM）になる。初代 Qwen-Image のパイプラインには同じ趣旨の修正（vLLM-Omni の
  [#7555](https://github.com/vllm-project/vllm-omni/issues/7555)）が入っているが、2.1 には無い
- **text encoder の層単位オフロードを宣言する。** 2.1 には、どの層を転送対象にするかの宣言（`OffloadPlan`）が無い
- **GGUF を text encoder に当てない。** vLLM-Omni は、事前量子化の形式を一覧（`PRE_QUANTIZED_METHODS`）で判別して text encoder から外すが、
  この一覧に `gguf` が無い。そのままだと BF16 の text encoder に GGUF 用の重みの枠が作られ、
  `Following weights were not initialized from checkpoint` で失敗する
- **層単位オフロードで重みの先頭を 256 バイト境界に揃える。** 下の「full-layer が落ちた原因」を参照
- **層単位オフロードの CPU 側の領域を、大きさどおりに pin する。** 下の「層単位オフロードで RAM が膨らんだ原因」を参照
- **量子化方式が混在する q・k・v の出力を正しい軸で連結する。** 下の「Q5_K_M・Q4_K_M が落ちた原因」を参照
- **ComfyUI 形式の GGUF を読めるようにする。** テンソル名の `model.diffusion_model.` を外し、Q8_0 などに量子化された 1 次元の重み（RMSNorm）を
  BF16 に戻す。abenzerps の Turbo 版がこの形式。[UC 版と Turbo 版の比較](turbo-compare.md) を参照
- **IQ3_S の dequant を Triton 版に替える。** vllm-gguf-plugin 0.0.5 の CUDA カーネルは IQ3_S の表（`iq3xs_grid`）が誤っていて、
  約 4% の要素が最大 3.3% 大きく復元される（[#83](https://github.com/yasutoshi-lab/Atelier/issues/83)。上流の
  [vllm-gguf-plugin#136](https://github.com/vllm-project/vllm-gguf-plugin/pull/136) で修正済み・未リリース）。IQ3_S だけ、gguf-py の表を使う
  Triton 版を通す。DiT にかかる `torch.compile` が Triton 版の中まで追うと落ちるので、`torch.compiler.disable` で包む。
  量子化のまま計算する行列積（`ggml_mul_mat_vec_a8` の GEMV など）も同じ誤った表を使うので、IQ3_S だけ Triton 版の dequant で
  BF16 に戻してから行列積をする。text encoder を GGUF にしたときの、1 トークンずつの生成（説明文・翻訳）がこちらを通る。
  Triton 版の GEMM（`ggml_mul_mat_a8_triton`）も正しいが、1 トークンでは 10〜25 倍遅かった（説明文 64 トークンで 78 秒）
- **text encoder を GGUF から組み立てる。** 環境変数 `QWEN_TE_GGUF` に、llama.cpp で量子化した Qwen3-VL 8B の
  言語側の GGUF（例: `TE-Q8_0.gguf`）を指定すると、BF16 の text encoder（16.4 GB）の safetensors を読む代わりにこれを使う。
  Turbo 版の `serve.sh`・`generate.py` は、BF16 も含めていつも GGUF を指定する
  （[#82](https://github.com/yasutoshi-lab/Atelier/issues/82)。`plugin/qwen21_gguf_patch/te_gguf.py`）。
  vLLM-Omni の GGUF 対応は DiT だけなので、パイプラインが呼ぶ `Qwen3VLForConditionalGeneration.from_pretrained` をその間だけ差し替える。
  重みの無いモデルを作り、言語側の線形層を、量子化済みの重みをそのまま持つ層（計算は vllm-gguf-plugin の `_fused_mul_mat_gguf`）に替え、
  埋め込みと norm は BF16 に戻して入れる。ビジョン部は量子化しない設計なので、llama.cpp の mmproj（`mmproj-F16.gguf`。TE の GGUF と
  同じディレクトリか `QWEN_TE_MMPROJ`）から BF16 に戻して入れる。mmproj が無ければ、ベースモデルの safetensors から読む。
  mmproj の重みは F16 なので、F16 の正規化数より小さい要素だけが BF16 の元の値から最大 3e-8 ずれる（F32 のバイアス・norm は一致）。
  RTX PRO 6000 で DiT BF16 × TE BF16 を比べると、文字からの生成は safetensors のときと画素まで同じ、参考画像ありは PSNR 48〜55 dB だった。
  言語側のテンソル名は gguf-py の対応表
  （`MODEL_ARCH.QWEN3VL`）で HF の名前に戻す（llama.cpp の変換は Qwen3 の q・k を並べ替えないので、値はそのまま使える）。
  IQ3_S の TE も、上の IQ3_S のパッチ（dequant と行列積）で正しく計算できる。
  RTX 4090 Laptop（16 GB）・DiT Q5_K_M で TE-Q8_0 にすると、RAM のピークが te-layer で 21.4 → 15.1 GiB、full-layer で 29.3 → 22.6 GiB、
  VRAM のピークが約 0.9〜1.1 GiB 減った。文字からの生成の時間は変わらず、参考画像ありの編集は 1 枚 12.4 → 14.5 秒と遅くなった。
  画像は BF16 の text encoder とほぼ同じ（PSNR の中央値 37.7 dB・参考画像ありは 48.1 dB）。説明文・翻訳（full-layer）は BF16 と同じ文が出て、
  空き VRAM に置ける層が増えるので速くなった（説明文 64 トークンで 18.2 → 3.9 秒、翻訳 4.2 → 1.1 秒）。結果は #82 を参照

- **画像の説明文を作る API（`POST /v1/images/describe`）を足す。** 上の 7 点（と 1 点）とは別の機能追加（`plugin/qwen21_gguf_patch/describe.py`）。
  text encoder は `Qwen3VLForConditionalGeneration` そのもので `lm_head` まで読み込まれているので、ワーカーに `generate` を呼ぶメソッドを足し、
  API サーバーのルーターに足したエンドポイントから、エンジンの `collective_rpc` で呼ぶ。`collective_rpc` はリクエストの合間に実行されるので、
  画像の生成とは直列になる。層単位オフロードのままでは 1 トークンごとに全層を転送するので、説明文を作る間だけ、空き VRAM に収まる数の
  言語モデルの層を GPU に置いたままにする。層単位オフロードは「層 i のフックが層 i+1 の CPU 側の重みを持ち、i の前に i+1 を先読みし、i の後で i を捨てる」
  環になっているので、置いたままにする層では、捨てる処理を「先読みの完了を待つだけ」に、持ち主の先読みを「GPU にあれば何もしない」に、
  フックのインスタンスの属性で差し替える。抜けるときに属性を消し、始める前に GPU に無かった層を解放するので、画像の生成から見た状態は変わらない
  （[使い方](usage.md#画像の説明文を作るimage-to-text)）

- **プロンプトを翻訳する API（`POST /v1/text/translate`）を足す。** `plugin/qwen21_gguf_patch/translate.py`。画像の説明文と同じく、読み込み済みの text encoder に
  画像なしの指示文（日本語↔英語の翻訳）で `generate` させる。文章を作る処理（`describe.generate_text`）と API の応答（`describe.rpc_response`）は説明文と共用（[使い方](usage.md#プロンプトを翻訳する日本語英語)）

vLLM-Omni を上げるときは、上流で直っていないか確かめてからこのパッチを外す。

## MiniMax-H3-Image の GGUF を読むところ

`plugin/qwen21_gguf_patch/h3_gguf.py`（#91）。自作の GGUF（#89）の DiT と TE を、vLLM-Omni の H3-Image のパイプライン
（`MiniMaxH3ImagePipeline`）で読む。Qwen-Image-2.1 の経路には触れない（H3-Image のクラスと、H3-Image で GGUF を指定したときだけ働く）。

**DiT。** GGUF は stable-diffusion.cpp の形式で、上流の safetensors と次の 4 点が違うので、読み込みの手前で上流の形に戻す
（vllm-gguf-plugin に H3-Image 用のアダプタを足す）。

| 違い | 読み方 |
|---|---|
| テンソル名の先頭に `model.diffusion_model.` が付く | 外す |
| `attn.qkv_proj` の行が q・k・v ごと（`[3, heads, head_dim]`）。公式はヘッドごと（`[heads, 3, head_dim]`） | 公式の並びに戻してから上流の `load_weights` に渡す（上流が q・k・v ごとに並べ替える）。量子化済みの重みも行単位で並べ替えられる |
| AdaLN が「厳密な表」（#89）。時刻ごとの出力を並べた `[out, 8]` の F32 の表と、時刻の格子（`adaln_t_table`）。時刻の埋め込みの重みは無い | 時刻の埋め込みを「格子で補間した one-hot」に、各ブロックの AdaLN の射影を「表の列を取り出す」に置き換える |
| 出力ヘッドが 6 本の PDD ヘッドの連結（ComfyUI 版の形） | 上流はベースモデルの `pdd_fused_heads.safetensors` でヘッドを差し替えるので、GGUF からはヘッド 0 だけを入れる |

- AdaLN の表の値は、上流と同じ計算（F32 の時刻埋め込み → SiLU → BF16 の線形層）の結果なので、取り出した値は上流の BF16 の出力と同じになる
  （RTX PRO 6000 で上流の計算と比べて、差は BF16 の 1 ulp 以内）。行列積にすると TF32 などで丸まるので、列を取り出す。
  上流の BF16 の AdaLN は 1 ブロック 520 MB・計 26 GB あるが、表は計 155 MB で済む
- 表が持つ時刻は、6 ステップの PDD のスケジュール（`pdd_config.json` の sigma）の 6 つと、参照画像の 0.999 だけ。ほかの時刻
  （ステップ数やスケジュールを変えた要求）は one-hot にならないので、エラーにする
- GGUF の形は、GGUFReader の `data` の形ではなく論理上の形（`shape`）で見る。BF16 のテンソルは `data` がバイト列（uint8）になり、
  1 次元でも要素数の 2 倍に見える。最初はここから head_dim を取って 256 と誤り、qkv の並べ替えを誤って画像が模様だけになった
- q・k・v と gate・up は 1 本のテンソルのまま量子化してあるので、融合層の中で量子化の型は混ざらない（#8 の問題は起きない）
- DiT も層単位で流す構成（full-layer）でも動く（256 バイト境界のパッチが効く）。画像は DiT を常駐させたときと画素まで同じ

**TE（Qwen3-VL-32B の先頭 50 層）。** 上流の H3 の TE（`MiniMaxH3Qwen3VLEncoder`）は HF の `from_pretrained` を使わない独自実装なので、
Qwen-Image-2.1 の差し替え方式（`te_gguf.py`）は使えない。`QWEN_TE_GGUF` に llama.cpp 形式の GGUF が指定されたら、

- 言語側の線形層を、vllm-gguf-plugin の GGUF の量子化方式で作る（量子化済みの重みのまま持ち、dequant → GEMM で計算する）
- パイプラインの重みの取得元から `text_encoder/` の safetensors（BF16・約 66 GB）を外し、GGUF から入れる。attn_q・attn_k・attn_v は
  `qkv_proj` の q・k・v、ffn_gate・ffn_up は `gate_up_proj` の 0・1 のシャードにする。q・k・v で型が混ざる層（Q4_K_M の attn_v だけ Q6_K など）は、
  シャードごとに計算して最後の軸で連結する（上の「量子化方式が混在する q・k・v」のパッチ）
- 埋め込みと norm は BF16 に戻して入れる。ビジョン部は mmproj（`mmproj-F16.gguf`）から入れる（Qwen-Image-2.1 と共通の処理）
- GGUF の TE は TP 1 だけ対応する

DiT を GGUF、TE を BF16（ベースモデルの safetensors）で読む組も動く。vllm-gguf-plugin は GGUF 以外の重みを「モデルのパラメータ名にあるもの」
だけに絞るが、上流の H3 の TE は HF の名前（`model.language_model.*`）を受け取って自分で読み替えるので、全部が捨てられていた。
モデルに H3 の TE があるときだけ、`text_encoder.` の重みを絞らずに渡す。

### 上流の BF16 との比較（#91）

RTX PRO 6000 Blackwell Max-Q 96 GB で、#90 で取った上流の BF16 の画像（`bench/upgrade_compare/h3_ref.py`）と同じプロンプト・シードで比べた
（`bench/h3_gguf/run.sh` → `bench/h3_gguf/compare_ref.py`）。1024×1024、6 ステップ。オフロードは、記載が無ければ TE だけ層単位で流す。

| DiT × TE | 生成 PSNR 中央値（最小）/ SSIM 中央値 | 編集 PSNR 中央値（最小）/ SSIM 中央値 | 1 枚の秒数（生成・編集） | VRAM ピーク |
|---|---|---|---|---|
| BF16 × Q8_0 | 24.1（20.3）/ 0.914 | 42.4（39.7）/ 0.994 | 5.2・8.4 | 46.8 GB |
| Q8_0 × BF16 | 25.2（19.8）/ 0.949 | 46.8（42.9）/ 0.996 | 6.0・9.3 | 27.4 GB |
| Q8_0 × Q8_0 | 27.6（20.1）/ 0.962 | 42.6（41.4）/ 0.994 | 5.6・8.8 | 27.1 GB |
| Q4_K_M × Q4_K_M | 17.4（16.5）/ 0.770 | 33.3（29.7）/ 0.974 | 5.5・8.8 | 18.2 GB |
| Q4_K_M × Q4_K_M・DiT も層単位 | 同上（画素まで同じ） | 同上 | 5.5・8.8 | 6.9 GB |

- 上流の BF16 は、生成 5.6〜5.7 秒・編集 8.8〜8.9 秒、VRAM のピーク約 47〜48 GB
- 生成は、TE の量子化で構図が少し変わるだけで PSNR が大きく下がる（BF16 × Q8_0 でも 24 dB）。見た目は Q8_0〜Q4_K_M とも同じ構図で、
  Q4_K_M では細部や小物の配置が変わる。#89 の sd.cpp での評価（sd.cpp の BF16 を基準）とは、Q8_0 で生成 −2.1 dB・編集 −4.1 dB、
  Q4_K_M で生成 −4.3 dB・編集 +1.8 dB の差（基準の実装が違う。推測だが、TE のビジョン部を mmproj から読む差も含む）
- 参照画像 2 枚の編集（`--ref2`、1 プロンプト × 2 シード）は、Q8_0 × Q8_0 で PSNR 41.1 dB（BF16 × BF16 を基準）、Q8_0 × BF16 で 44.1 dB。
  1 枚 12.3〜12.9 秒（上流の BF16 は 12.1 秒）
- Qwen-Image-2.1 への影響は無い。同じ GPU で Turbo DiT Q8_0 × TE Q8_0（none・te-layer）を `main` とこのパッチで流すと、画像は画素まで同じ、説明文・訳文も同じ文だった（`bench/upgrade_compare/gen.py`・`compare.py`）
- 一般向けの GPU での計測と、見積もりの係数（`autoconfig.py`）の実測での直しは #95

## MiniMax-H3-Image の説明文・翻訳（TE の残層）

`plugin/qwen21_gguf_patch/h3_describe.py`（#153）。MiniMax-H3-Image の text encoder は Qwen3-VL-32B-Instruct そのもの（上流の
`text_encoder/` は 64 層と `lm_head` を持ち、シャードの SHA256 も Qwen3-VL-32B-Instruct と同じ）だが、画像の生成には 50 層目の出力しか使わない。
上流の vLLM-Omni の H3 の text encoder は 50 層だけを作り、#89 の GGUF も 50 層に切ってある。50 層の出力に最後の norm と `lm_head` を
当てても、意味のある文にはならなかった（PPL は約 110 万）。

- **残層の GGUF。** 公開済みの `text_encoder/TE-*.gguf` は変えず、切った層 50〜63 を量子化ごとに `text_encoder_tail/TE-*-tail.gguf` として足した
  （HF のリビジョン `2d29043`）。64 層を #89 と同じ llama.cpp・同じオプションで量子化し、層 50〜63 のテンソルを量子化し直さずに写したもの。
  64 層の量子化と公開済みの本体を比べると、同じ型のテンソルはバイト単位で一致した（違いは `_M` 系などの層ごとの精度の配分による型だけ）。
  本体＋残層の PPL は 8.8〜10.2 で、64 層を直接量子化したもの（Q4_K_M で 7.756 対 7.739、512 トークン × 40 チャンク）と同じ
- **読み方。** 残層の 14 層・最後の norm（本体の `output_norm`）・`lm_head`（本体の `output`）を、上流と同じ部品（`MiniMaxH3Qwen3VLTextDecoderLayer` など）
  で組み、`H3TextTail` にまとめる。text encoder のモジュールとしては登録しない（`__dict__` に置く）ので、画像の生成のオフロード・
  重みの読み込みの確認・デバイスの移動の対象にならない。tail の GGUF のメタデータ（`atelier.te_tail.*`）で、本体のファイル名と層の番号を確かめる
- **文章の生成。** 上流の text encoder は KV キャッシュを持たないので、文章を作る間だけ、注意機構の forward を KV キャッシュ付きに差し替える。
  層そのものを呼ぶので、層単位オフロードのフックはいつもどおり働く。残層は CPU に置き、文章を作る間だけ空き VRAM に入る層を GPU に載せる
  （入らない層は使うたびに載せて下ろす）。先頭の 50 層は、Qwen-Image-2.1 の説明文と同じく、空き VRAM に入る数だけ GPU に置いたままにする
- **画像の生成への影響。** 残層を読んだサーバーと読まないサーバーで、同じシードの画像は画素まで一致した（RTX PRO 6000、Q4_K_M・full-layer）
- **速さとメモリ（2026-11-18）。** 1 トークンごとに、GPU に置ききれない層を CPU から送るので、VRAM の小さい GPU では遅い
  （オフロードの組の速さは、送る量で決まると見ている。推測）

| 端末 | 組（full-layer） | 説明文（画像 1 枚・プロンプト 1,043 トークン） | 翻訳 | GPU に置いたままの層 |
|---|---|---|---|---|
| RTX PRO 6000 96 GB | DiT Q4_K_M × TE Q4_K_M＋残層 | 120 トークン 21.2 秒 | 14 トークン 5.1 秒 | 64 層すべて |
| RTX 3060 12 GB・RAM 48 GB | DiT Q4_K_M × TE IQ3_S＋残層 | 200 トークン 522 秒 | 12 トークン 35.2 秒 | 先頭 50 層のうち 18 層 |

  ベンチマーク（`bench/run.sh --h3-text`）では、RTX PRO 6000 のオフロードなしの組で 200 トークン 31.6〜40.6 秒、RTX 3060 で約 545 秒だった
  （[端末ごとの生成速度](benchmarks.md#minimax-h3-image)）

  - RTX 3060 では、説明文を作る間の VRAM のピークが 11.9 GB（総容量 12 GB）。画像の生成は残層を読んでも 1 枚 48 秒で変わらない
  - RTX 3060 で accuracy が選ぶ DiT Q6_K × TE IQ3_S に残層（2.9 GB）を足すと、メモリの上限（43G）に張り付いて 720 秒でも起動しなかった。
    見積もり（42.2 GiB＋残層）も予算（43.1 GiB）を超えるので、`autoconfig.py` はこの組では残層を読まない
- 残層を読んでいないときに説明文・翻訳を頼むと、`501` と「TE の残層が要ります」を返す。`serve.sh` は、読んだかどうかを `logs/server.json` の
  `text_generation` に書き、Web アプリはそれで「説明」の画面と翻訳のボタンを出し分ける

## full-layer が落ちた原因

DiT を層単位で流すと、最初は `CUDA error: misaligned address` で落ちた。`torch.compile` を切っても、場所が Triton の GGUF カーネルに
移るだけで同じだった。

vLLM-Omni の層単位オフロード（`LayerwiseOffloadHook._to_cpu`）は、1 層分の重みをデータ型ごとに 1 本の連続した領域へ隙間なく詰め、
GPU 側ではその領域を位置で切り出して各重みの実体にする。GGUF の DiT では `uint8` の領域に、量子化済みの重み（`qweight`）と
1 バイトの種別（`qweight_type`）が交互に並ぶ。このため後ろの重みの先頭が 16 バイト境界からずれ、まとめて読み込む Triton カーネルが
不正なアドレスを読む。DiT の 1 層では、詰め物なしだと 12 個中 8 個の重みが境界からずれていた。text encoder は BF16 だけなので、
te-layer では起きない。

パッチは、詰めるときに各重みの開始位置を 256 バイト境界まで進める。環境変数 `QWEN21_LAYERWISE_ALIGN=0` で外せる。
同じ条件（Q8_0・512×512・4 ステップ）で外すと落ち、付けると通ることを確かめた。full-layer の画像は te-layer の画像とほぼ一致する
（512×512・20 ステップ・seed 42 で画素の平均差 0.90、PSNR 41.2 dB）。

## 層単位オフロードで RAM が膨らんだ原因

MiniMax-H3-Image を RTX 3060 12GB・RAM 48GB で測ったとき（#95）、full-layer の組が、DiT を層単位オフロードに移す途中で
計測の RAM 上限（41 GiB）を超えて止まった。重みが計 21.5 GB の DiT IQ3_S × TE IQ3_S でも 41 GiB を超え、それより大きい
DiT Q4_K_M × TE IQ3_S（25.5 GB）は上限の手前（40.4 GiB）で動くという、大きさと逆の結果だった。

層単位オフロードは、1 層分の重みを詰める CPU 側の領域を `torch.empty(..., pin_memory=True)` で取る。PyTorch の pinned memory の割り当て
（`CachingHostAllocator`）は、大きさを 2 の累乗に切り上げる。たとえば 130 MiB の層は 256 MiB を使う。層の大きさが 2 の累乗を少し
超えるモデルほど、RAM を 2 倍近く使う。

パッチは、普通に取った領域を `cudaHostRegister` で pin し、大きさどおりにする。PyTorch からも pinned として扱われ（`is_pinned()` が真）、
GPU への非同期の転送もそのまま使える。登録した領域はサーバーが終わるまで使うので、登録は解除しない。環境変数 `QWEN21_PIN_REGISTER=0` で外せる。
修正後は、DiT IQ3_S × TE IQ3_S が 34.7 GiB、DiT Q4_K_M × TE IQ3_S が 36.1 GiB（いずれもロード時のピーク）で動いた。
Qwen-Image-2.1 の te-layer・full-layer も同じ処理を通るので、RAM は減る方向に変わるはず（測り直していないので推測）。見積もりの係数は
修正前の実測のままなので、多めに見積もる。

## Q5_K_M・Q4_K_M が落ちた原因

Q5_K_M と Q4_K_M は、サーバーの起動時のウォームアップで `qkv.split` の形が合わずに落ちていた（#8）。

```text
split(*(FakeTensor(..., size=(1, 3*s87, 4096)), [4096, 4096, 4096]), dim=-1):
  Split sizes add up to 12288 but got the tensor's size of 4096
```

この 2 つは、各層の `to_q`・`to_k` が Q5_K / Q4_K、`to_v` が Q6_K で量子化されている（K-quant の「_M」は、一部の重みを
1 段細かい形式にする）。vLLM は q・k・v を 1 つの層（`to_qkv`）にまとめて読むので、その層の中で量子化方式が混ざる。
ほかの量子化（BF16・Q8_0・Q6_K・Q4_0）は q・k・v が同じ形式なので起きない。

vllm-gguf-plugin 0.0.5 の拡散モデル用の `DiffusionGGUFLinearMethod.apply` は、形式が混在する層では q・k・v を別々に計算して
`torch.cat(result, axis=1)` で連結する。言語モデル用の元の実装では入力が `(トークン数, 次元)` の 2 次元なので `axis=1` で正しいが、
拡散モデルの入力は `(バッチ, トークン数, 次元)` の 3 次元で、`axis=1` だとトークンの軸で連結されてしまう。
結果は `(1, 3×トークン数, 4096)` になり、本来の `(1, トークン数, 12288)` にならない。パッチはこの分岐だけを置き換え、最後の軸で連結する。

修正後は 2 つとも te-layer・full-layer で起動し、生成できた。512×512・8 ステップ・同じシードで Q8_0 と比べた PSNR は
Q5_K_M が 35.1 dB、Q4_K_M が 30.6 dB で、構図は同じだった。上流の vllm-gguf-plugin で直ったら、このパッチは外す。

## 実測

RTX 4090 Laptop 16 GB・RAM 64 GB、Q8_0、2026-11-02。各条件 1 回の計測。

| オフロード | 条件 | ロード | 1 枚あたり | VRAM ピーク | RAM |
|---|---|---:|---:|---:|---:|
| te-layer | 512×512・20 ステップ・CFG 4.0 | 54.5 秒 | 7.2 秒 | 未計測 | 未計測 |
| te-layer | 1024×1024・50 ステップ・CFG 4.0 | 48.1 秒 | 83〜123 秒 | 14,077 MiB | 20.4 GiB |
| full-layer | 512×512・20 ステップ・CFG 4.0 | 55.5 秒 | 8.9 秒 | 6,561 MiB | 28.3 GiB |
| full-layer | 1024×1024・50 ステップ・CFG 4.0 | 54.1 秒 | 148.4 秒 | 6,561 MiB | 29.8 GiB |

te-layer の 1024×1024 は `prompts/sample.txt` の 3 プロンプトを続けて作った値で、英語の 2 枚が 83 秒と 86 秒、日本語の 1 枚が 123 秒だった。
full-layer は英語の 1 枚。VRAM ピークは `nvidia-smi` を 0.5 秒間隔で記録した最大値で、ほかのプロセスの使用分も含む。
RAM はジョブの cgroup のプロセスメモリと共有メモリの合計の最大値で、ファイルキャッシュは含まない。te-layer の値はサーバー起動中に測った。

### 参考画像から生成する場合（#12）

2026-11-05、Q8_0。参考画像は 1024×768 の 1 枚（自作の生成画像）、出力は `auto` の 1184×896、50 ステップ。`cli.py` で連続して生成した値。
比較のため、同じサーバー・同じサイズの text-to-image も測った。

| オフロード | 条件 | 結果 | 1 枚あたり | VRAM ピーク |
|---|---|---|---:|---:|
| te-layer | 参考画像あり・CFG 1.0 | 2 枚とも成功。ただし別の回では同じ条件で VRAM 不足になった | 65〜70 秒 | 15,927 MiB |
| te-layer | 参考画像あり・CFG 4.0 | VRAM 不足（`CUDA out of memory`） | — | 15,937 MiB |
| full-layer | 参考画像あり・CFG 4.0 | 3 枚とも成功 | 147〜183 秒 | 11,425 MiB |
| full-layer | 参考画像なし・CFG 4.0（比較） | 3 枚とも成功 | 159〜165 秒 | 11,437 MiB |

- te-layer では、参考画像の分だけ DiT のトークンが増え（1024×1024 相当で約 4,000）、注意機構の作業領域が足りなくなる。
  CFG 4.0 はネガティブ側も計算するので、768×768 の出力でも落ちた。CFG 1.0 は収まることもあるが、VRAM の余りが無く、
  直前の生成で確保されたメモリ（CUDA グラフなど）の状態によって落ちる。**参考画像を使うときは full-layer にする**
- full-layer では、参考画像があっても時間・VRAM は text-to-image とほぼ同じだった。text と参考画像の部分は、1 回目のステップで計算した
  K/V を残りのステップで使い回す作り（プレフィックスの KV キャッシュ）になっている
- VRAM 不足のときは HTTP 500 が返り、`cli.py` は full-layer を勧めるメッセージを出す。
  VRAM 不足が続くと、サーバーが終了することがあった（後述の量子化の比較で、te-layer の 4 構成で計 5 回）。その場合は起動し直す

#### 量子化を強めれば te-layer で使えるか

使えなかった（2026-11-05）。Q8_0・Q6_K・Q5_K_M・Q4_K_M を te-layer と full-layer で起動し、上と同じ参考画像・出力サイズで、
「雪の夜にする」「椅子に猫を足す」の 2 プロンプト（シード 1）を CFG 4.0 と CFG 1.0 で生成した。
各条件の最初に計測しない 1 枚を生成してから測り、メモリ上限（MemoryHigh 44G・MemoryMax 48G・スワップ 0）を付けて流した。

| 量子化 | 読み込み直後の VRAM（te-layer） | te-layer・CFG 4.0 | te-layer・CFG 1.0 | full-layer・CFG 4.0 | full-layer・CFG 1.0 | Q8_0・full-layer との差（CFG 4.0） |
|---|---:|---|---:|---:|---:|---|
| Q8_0 | 10.90 GiB | 2 枚とも VRAM 不足 | 63〜67 秒 | 153〜154 秒 | 82〜86 秒 | （基準） |
| Q6_K | 9.28 GiB | 2 枚とも VRAM 不足 | 65〜70 秒 | 145〜147 秒 | 70〜71 秒 | PSNR 29.8 dB・SSIM 0.959 |
| Q5_K_M | 8.84 GiB | 2 枚とも VRAM 不足 | 66〜68 秒 | 135〜137 秒 | 69〜70 秒 | PSNR 28.8 dB・SSIM 0.938 |
| Q4_K_M | 8.40 GiB | 2 枚とも VRAM 不足 | 66〜67 秒 | 133〜136 秒 | 68〜69 秒 | PSNR 26.6 dB・SSIM 0.929 |

- **te-layer・CFG 4.0 は、Q4_K_M まで強めても収まらない。** full-layer の読み込み直後は 4.06 GiB、生成中のピークは
  約 11.1〜11.4 GiB なので、参考画像あり・CFG 4.0 の作業領域は約 7 GiB と見積もれる。te-layer では Q4_K_M でも
  8.40 + 約 7 GiB で、GPU の 15.57 GiB を超える。量子化で減るのは重みの分（Q8_0 → Q4_K_M で 2.5 GiB）だけで、作業領域は変わらない
- **te-layer・CFG 1.0 は、どの量子化でも計測した 2 枚は成功した。** ただし Q6_K では、直前に VRAM 不足が起きたサーバーで
  計測しない 1 枚が VRAM 不足になった。VRAM ピークはどれも 15.6〜15.9 GiB で、余りはほとんど無い
- **full-layer は、強い量子化ほど速い。** 1 ステップごとに重みを CPU から転送するので、重みが小さいほど転送が減る。
  CFG 4.0 では Q8_0 の 154 秒に対し、Q4_K_M で 135 秒（約 12% 短い）。CFG 1.0 では 84 秒から 69 秒になった
- **te-layer の速さは量子化でほとんど変わらない**（CFG 1.0 で 65〜67 秒）。DiT の重みは GPU に常駐していて、転送が無い
- **画質**: 構図・置き換えはどの量子化でも同じで、並べても違いは細部（猫の毛並み、雪の粒）に限られる。
  Q8_0 との PSNR は、強い量子化ほど下がる。CFG 1.0 では Q6_K 35.5 dB、Q5_K_M 32.8 dB、Q4_K_M 27.6 dB
- 同じ量子化の te-layer と full-layer は、CFG 1.0 で画素まで同じ画像になった（Q8_0・Q5_K_M・Q4_K_M）。
  Q6_K だけ差が出たのは、te-layer の 1 枚目がサーバーを起動し直した直後の生成だったため（起動直後の 1 枚は少し変わる）

**VRAM 16 GB で参考画像を使うなら、full-layer に Q5_K_M か Q4_K_M を組み合わせるのが速い。**
画質を優先するなら Q8_0・full-layer のまま。CFG 1.0 で足りるなら te-layer（1 枚 65 秒前後）も使えるが、VRAM の余りが無い。

再現手順と記録:

```bash
MEM_HIGH=44G MEM_MAX=48G MEM_SWAP_MAX=0 scripts/run_job.sh qwen-quant-bench bench/quant_bench/run.sh outputs/quant-bench <参考画像>
```

生データ（1 枚ごとの成否・時間・VRAM）、集計（`summary.json`）、並べた画像は、git の履歴から取り出せる（2026-11-14 に `bench/archive/` ごと消した）。

**画質**: カフェの写真を雪の夜にする・椅子に猫を足す、では構図を保ったまま狙いどおりに変わった
（[例](results/image-input-20261105/cafe_snow_cat.jpg)。左から参考画像、雪の夜、猫）。
一方、リンゴの写真で「リンゴを洋梨に替える」と指示した例では、構図と置き換えは合っているものの、画面全体がざらついた
（[例](results/image-input-20261105/apple_to_pear_grainy.jpg)）。同じ指示で次を試したが、どれもざらつきは変わらなかった。

| 試したこと | 結果 |
|---|---|
| 量子化を Q8_0 → BF16 | 同じようにざらつく |
| GGUF を UC 版 → Turbo 版（8 ステップ・CFG 1.0 も） | 同じようにざらつく |
| CUDA グラフを止める（`--no-enable-cuda-graph-decode`） | 画素まで同じ |
| text encoder の vision tower を層単位オフロードから外す | 画素まで同じ |
| VAE のタイル処理を止める | 細部が少し変わるだけ |

量子化・このリポジトリのパッチ・オフロードは原因ではない。残る候補は、vLLM-Omni の 2.1 の実装か、abenzerps の 2 つの GGUF に共通する
元の重みで、公式の DiT の重み（このリポジトリでは取得していない）で試せば切り分けられる（推測）。

#### 参考画像を複数使う場合

既定（Q5_K_M・full-layer）でも、参考画像 2 枚は VRAM 不足になった（2026-11-06）。1 ステップ目の DiT の計算中に落ちる。

原因は、text と参考画像の K/V を全 32 層ぶん VRAM に置く仕組み（プレフィックスの KV キャッシュ）と見ている（推測）。
DiT の隠れ次元は 4,096（32 ヘッド × 128）なので、K と V を BF16 で持つと 1 トークン・全層で 512 KiB になる。
参考画像 1 枚は約 4,000 トークン（1024×1024 相当）なので約 2 GiB、CFG ではネガティブ側も持つので約 4 GiB 増える。
1 枚で作業領域が約 7 GiB になった（[前節](#量子化を強めれば-te-layer-で使えるか)）のとも合う。

vLLM-Omni には、この K/V を FP8 で持つ設定（`extras.prefix_kv_cache_dtype`）がある。`serve.sh` は環境変数 `QWEN_PREFIX_KV` を
`--stage-overrides '{"0":{"extras":{"prefix_kv_cache_dtype":...}}}'` として渡す。Q5_K_M・full-layer・CFG 4.0・50 ステップ、
出力 1024×1024（参考画像 1 枚のときは 1184×896）で測った。参考画像は、カフェ（1024×768）・リンゴ（1024×1024）・老人の肖像（1024×1024）。

| `QWEN_PREFIX_KV` | 参考画像 1 枚 | 2 枚 | 3 枚 | BF16 との差（1 枚） |
|---|---|---|---|---|
| `auto`（BF16） | 127 秒・11,149 MiB | VRAM 不足（ピーク 15,821 MiB） | — | （基準） |
| `fp8_v`（V だけ FP8） | 134 秒・10,209 MiB | 149 秒・14,301 MiB | VRAM 不足（ピーク 15,843 MiB） | PSNR 43.4 dB・SSIM 0.996 |
| `fp8`（K と V を FP8） | 134 秒・9,271 MiB | 151 秒・12,203 MiB | 170 秒・15,179 MiB | PSNR 34.7 dB・SSIM 0.987 |

- 各 1 枚の計測。VRAM は `nvidia-smi` のピーク（ほかのプロセスの分を含む）
- 参考画像なし（text-to-image）では、VRAM ピークはどれも 6,555 MiB で変わらない。`fp8_v` と `auto` の差は PSNR 46.9 dB だった
- `fp8_v` と `fp8` のどちらでも、2 枚目のリンゴを 1 枚目の椅子に置く、3 枚目の老人をその隣に座らせる、という指示どおりになった
- **既定は `fp8_v` にした。** 見た目は BF16 と変わらず、2 枚まで使える。3 枚使うときは `QWEN_PREFIX_KV=fp8` で起動する。
  4 枚は、`fp8` の 3 枚で上限近くまで使ったので収まらないと見ている（推測。試していない）

![参考画像 3 枚（カフェ・リンゴ・老人）と、2 枚（fp8_v）・3 枚（fp8）から作った画像](results/multi-ref-20261106/refs_two_three.jpg)

左から参考画像 3 枚、2 枚（カフェとリンゴ）から作った画像（`fp8_v`）、3 枚から作った画像（`fp8`）。
参考画像 1 枚で K/V の持ち方を変えた比較は [`one_ref_kv_dtype.jpg`](results/multi-ref-20261106/one_ref_kv_dtype.jpg)（左から `auto`・`fp8_v`・`fp8`）。

#### プロンプトで参考画像を指す書き方

パイプライン（`pipeline_qwen_image_21.py` の `_get_qwen_prompt_embeds`）は、参考画像に渡した順で `<image1>`・`<image2>`… を付け、
そのあとにユーザーのプロンプトをつなげてテキストエンコーダへ渡す。

```
<|im_start|>user
<image1><|vision_start|><|image_pad|><|vision_end|> <image2><|vision_start|><|image_pad|><|vision_end|>{プロンプト}<|im_end|>
```

- `<image1>` は特殊トークンではない。トークナイザでは `<`・`image`・`1`・`>` に分かれる、ただの文字列
- ファイル名はプロンプトに入らない。画像を指せるのは順番だけ。順番は `cli.py` の `--image` を書いた順（`:image` ではパスを並べた順）

どの表記で画像を指すと指示どおりになるかを比べた（2026-11-07）。参考画像は生成した架空の人物 2 人
（A: 長い黒髪・公園・赤チェックのシャツ、B: 白髪で眼鏡・白いレンガ壁・黄色いレインコート）。
人物と服の組み合わせでは、ラベルを読まなくても内容から役割がわかってしまうので、人物どうしにした。
指示は「1 枚目の人物に 2 枚目の人物の服を着せる。1 枚目の顔・髪・ポーズ・背景は変えない」で、次の 3 通りに書いた。

| 表記 | プロンプト |
|---|---|
| tag | `Dress the person in image1 in the outfit worn by the person in image2. Keep the face, hairstyle, pose and background of image1 unchanged.` |
| ordinal | `Dress the person in the first image in the outfit worn by the person in the second image. Keep the face, hairstyle, pose and background of the first image unchanged.` |
| both | `Dress the person in image1 (the first image) in the outfit worn by the person in image2 (the second image). Keep the face, hairstyle, pose and background of image1 (the first image) unchanged.` |

順番を AB と BA の両方で渡し、seed 1・2 で生成した（3 表記 × 2 順 × 2 seed = 12 枚）。
Q5_K_M・full-layer・`fp8_v`・CFG 4.0・50 ステップ・896×1184 で、1 枚 143〜150 秒。

| 表記 | 背景が 1 枚目のもの | 服が 2 枚目のもの | 顔が 1 枚目の人物 |
|---|---|---|---|
| tag（`image1`） | 4/4 | 4/4 | 3/4（BA の seed 2 で 2 枚目の顔になった） |
| ordinal（`the first image`） | 4/4 | 4/4 | 4/4 |
| both（併記） | 4/4 | 4/4 | 1/4（AB の seed 2、BA の seed 1・2 で 2 枚目の顔になった） |

- **順番の対応は効いている。** 12 枚すべてで背景は 1 枚目、服は 2 枚目から取り、順番を入れ替えると結果も入れ替わった
- 失敗はすべて、2 枚目の人物の顔が来るもの（服と一緒に人物ごと持ってくる）。同じ表記でも seed によって出たり出なかったりした
- ordinal がいちばん安定し、併記がいちばん崩れた。各 4 枚なので、tag と ordinal の差は偶然の範囲かもしれない（推測）。
  併記が崩れた理由はわからない（括弧付きの参照を繰り返して文が長くなったためかもしれない。推測）

![順番 AB（上 2 行）と BA（下 2 行）。各行は左から参考画像 2 枚、tag・ordinal・both](results/prompt-ref-20261107/order_notation.jpg)

上 2 行が順番 AB、下 2 行が BA（各行の左 2 枚が渡した参考画像、続けて tag・ordinal・both。上の行が seed 1、下の行が seed 2）。

## 検証の範囲

- 確かめたのは、テキストからの画像生成（オフライン生成とサーバー経由。curl・OpenAI SDK・`request.py`・`cli.py`・`webui.py`）と、
  参考画像からの生成（サーバー経由。`cli.py`・`webui.py`。参考画像 1〜3 枚）。参考画像 4 枚、マスクを使ったインペイント（`mask_image`）、
  オフライン生成（`generate.py`）での参考画像は試していない
- Qwen-Image-2.1 は、vLLM-Omni 公式ドキュメントの GGUF 対応表にもオフロード対応表にも載っていない。動いているのは上記のパッチを当てた状態
- 同じ GGUF リポジトリの NVFP4 版（`qwen-image-2.1-UC-NVFP4.safetensors`）は使えない。中身が ComfyUI 用の形式で、
  vLLM-Omni が読む NVIDIA ModelOpt 形式と違う。加えて vLLM-Omni の NVFP4 は Blackwell 世代（compute capability 10.0 以上）でしか
  検証されておらず、Ada 世代の RTX 4090 には FP4 の演算器が無い

## 参考リンク

- GGUF 版のモデルカード（使っているリビジョン `7959e65` のファイル一覧・ライセンス）: https://huggingface.co/abenzerps/Qwen-Image-2.1-Uncensored-Quantized/tree/7959e658915f52274897fb573ffeda49de8dc16b
- ベースモデル: https://huggingface.co/Qwen/Qwen-Image-2.1
- vLLM-Omni の Qwen-Image-2.1 レシピ（公式の動かし方）: https://github.com/vllm-project/vllm-omni/blob/main/recipes/Qwen/Qwen-Image-2.1.md
- vLLM-Omni の GGUF 対応表: https://github.com/vllm-project/vllm-omni/blob/main/docs/user_guide/quantization/gguf.md
- GGUF を vLLM で読むプラグイン: https://github.com/vllm-project/vllm-gguf-plugin
