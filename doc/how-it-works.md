# 仕組み

## 部品と置き場所

Qwen-Image-2.1 は 3 つの部品でできている。プロンプトを数値表現に変える text encoder（Qwen3-VL 8B）、
その表現を手がかりにノイズから画像を作り出す本体（DiT。Diffusion Transformer の略）、できた結果を画像に戻す VAE だ。
GGUF に入っているのは DiT だけで、残りはベースモデル `Qwen/Qwen-Image-2.1` から読む。ベースモデルの BF16 版 DiT（約 14 GB）は
使わないので、`download.sh` は取得しない。

| 部品 | 取得元 | サイズ |
|---|---|---:|
| DiT | `abenzerps/Qwen-Image-2.1-Uncensored-Quantized` の GGUF（量子化は自動選択） | 4.2〜14.2 GB |
| text encoder | `Qwen/Qwen-Image-2.1` の `text_encoder/`（BF16） | 17.5 GB |
| VAE | `Qwen/Qwen-Image-2.1` の `vae/` | 1.35 GB |

## 量子化とオフロード方式の自動選択

`scripts/autoconfig.py` が端末の CPU・RAM・VRAM を検出し、量子化 6 種とオフロード方式 2 種の全組み合わせについて、必要な VRAM と RAM を見積もる。
収まる組み合わせのうち、画質（量子化の精度）の高いものを選び、同じ量子化なら転送の少ない方式を選ぶ。
`download.sh`・`serve.sh`・`generate.py` はどれもこの選択に従うので、端末ごとに設定を書き換える必要はない。

```
$ python3 scripts/autoconfig.py
CPU : Intel(R) Core(TM) i9-14900HX（32 スレッド, x86_64）
RAM : 62.5 GiB
GPU : NVIDIA GeForce RTX 4090 Laptop GPU（VRAM 16.0 GiB, compute capability 8.9）

量子化     オフロード           VRAM 見積     RAM 見積  判定
BF16    none           34.1 GiB   10.5 GiB  -
BF16    te-layer       20.4 GiB   24.2 GiB  -
Q8_0    none           28.0 GiB   10.5 GiB  -
Q8_0    te-layer       14.3 GiB   24.2 GiB  選択
Q6_K    te-layer       12.7 GiB   24.2 GiB  収まる
...
→ Q8_0 / te-layer（qwen-image-2.1-UC-Q8_0.gguf）
```

オフロード方式は 2 種類ある。`none` はすべての部品を GPU に置く。`te-layer` は text encoder の層を CPU メモリに置き、
推論のたびに 1 層ずつ GPU へ転送する（DiT と VAE は GPU に常駐）。text encoder が動くのは 1 枚につき 1 回なので、
転送のぶん遅くなるのはその 1 回だけだ。

見積もりの係数は、RTX 4090 Laptop（VRAM 16 GB・RAM 64 GB）で Q8_0・te-layer・1024×1024・CFG ありを測った値から決めている。
見積もりから外れやすい点もある。

- VRAM の作業領域（約 2.8 GiB）は 1024×1024 の値で、それより大きい画像では足りなくなる可能性がある【推定】
- RAM は te-layer でだけ実測した（プロセス 1.6 GB と共有メモリ 19.3 GB）。`none` の RAM は推定
- 机上の選択結果は、VRAM 12 GB / RAM 32 GB で Q4_K_M・te-layer、24 GB で BF16・te-layer、48 GB 以上で BF16・オフロードなしになる。
  実機で確かめたのは 16 GB / 64 GB（Q8_0・te-layer）だけで、Q8_0 以外の量子化と `none` は動かしていない

VRAM が 12 GB を切る端末では、収まる組み合わせが無いとして止まる。DiT まで層単位で流せば 8 GB 級でも収まる計算になるが、
GGUF の DiT と組み合わせると、vLLM-Omni 0.32.0 では Triton の GGUF カーネルが `misaligned address` で落ちた（Q8_0 で確認。
`torch.compile` を切っても同じ）。このため候補から外している。

## vLLM-Omni へのパッチ

vLLM-Omni 0.32.0 は Qwen-Image-2.1 の GGUF にも、te-layer の構成にも対応していない。最初は vLLM-Omni 標準の、部品を丸ごと入れ替える
オフロードを試したが、初期化の途中で GPU の 15.5 GB を使い切って止まった。`plugin/qwen21_gguf_patch` はそこを 3 点補う。
site-packages は書き換えず、`vllm.general_plugins` のエントリポイントとして全プロセスで読み込ませている。

- **初期化を CPU で行う。** 2.1 のパイプラインは、オフロードを指定しても text encoder と VAE を初期化の時点で GPU に載せるため、
  17.5 GB の text encoder でメモリ不足（OOM）になる。初代 Qwen-Image のパイプラインには同じ趣旨の修正（vLLM-Omni の
  [#7555](https://github.com/vllm-project/vllm-omni/issues/7555)）が入っているが、2.1 には無い
- **text encoder の層単位オフロードを宣言する。** 2.1 には、どの層を転送対象にするかの宣言（`OffloadPlan`）が無い
- **GGUF を text encoder に当てない。** vLLM-Omni は、事前量子化の形式を一覧（`PRE_QUANTIZED_METHODS`）で判別して text encoder から外すが、
  この一覧に `gguf` が無い。そのままだと BF16 の text encoder に GGUF 用の重みの枠が作られ、
  `Following weights were not initialized from checkpoint` で失敗する

vLLM-Omni を上げるときは、上流で直っていないか確かめてからこのパッチを外す。

## 実測

RTX 4090 Laptop 16 GB・RAM 64 GB、Q8_0・te-layer、2026-11-02。各条件 1 回の計測。

| 条件 | ロード | 1 枚あたり | VRAM ピーク |
|---|---:|---:|---:|
| 512×512・20 ステップ・CFG 4.0 | 54.5 秒 | 7.2 秒 | 未計測 |
| 1024×1024・50 ステップ・CFG 4.0 | 48.1 秒 | 83〜123 秒 | 14,077 MiB |

1024×1024 は `prompts/sample.txt` の 3 プロンプトを続けて作った値で、英語の 2 枚が 83 秒と 86 秒、日本語の 1 枚が 123 秒だった。
VRAM ピークは `nvidia-smi` を 0.5 秒間隔で記録した最大値で、ほかのプロセスの使用分も含む。

## 検証の範囲

- 確かめたのは、テキストからの画像生成（オフライン生成とサーバー経由。curl・OpenAI SDK・`request.py`・`cli.py`）。
  画像を入力に渡す生成（編集）は試していない
- Qwen-Image-2.1 は、vLLM-Omni 公式ドキュメントの GGUF 対応表にもオフロード対応表にも載っていない。動いているのは上記のパッチを当てた状態
- 同じ GGUF リポジトリの NVFP4 版（`qwen-image-2.1-UC-NVFP4.safetensors`）は使えない。中身が ComfyUI 用の形式で、
  vLLM-Omni が読む NVIDIA ModelOpt 形式と違う。加えて vLLM-Omni の NVFP4 は Blackwell 世代（compute capability 10.0 以上）でしか
  検証されておらず、Ada 世代の RTX 4090 には FP4 の演算器が無い

## 参考リンク

- GGUF 版のモデルカード（ファイル一覧・ライセンス）: https://huggingface.co/abenzerps/Qwen-Image-2.1-Uncensored-Quantized
- ベースモデル: https://huggingface.co/Qwen/Qwen-Image-2.1
- vLLM-Omni の Qwen-Image-2.1 レシピ（公式の動かし方）: https://github.com/vllm-project/vllm-omni/blob/main/recipes/Qwen/Qwen-Image-2.1.md
- vLLM-Omni の GGUF 対応表: https://github.com/vllm-project/vllm-omni/blob/main/docs/user_guide/quantization/gguf.md
- GGUF を vLLM で読むプラグイン: https://github.com/vllm-project/vllm-gguf-plugin
