# モデルと生成物のライセンス（Qwen Research License）

このリポジトリには 2 つのライセンスが関わる。

| 対象 | ライセンス | 商用利用 |
|---|---|---|
| このリポジトリのコード・文書 | [Apache License 2.0](LICENSE) | できる（Apache-2.0 の条件に従う） |
| モデル（下記）と、モデルで作った生成物 | [Qwen Research License Agreement](https://huggingface.co/Qwen/Qwen-Image-2.1-Turbo/blob/main/LICENSE) | **できない**（研究・評価目的に限る） |

このリポジトリはモデルの重みを含まない。`scripts/download.sh` が各配布元から取得し、利用者は配布元の条件に従う。

## 対象のモデル

| モデル | 取得元 | ライセンス（モデルカード上の表記） |
|---|---|---|
| Qwen-Image-2.1（text encoder・VAE を使う） | [`Qwen/Qwen-Image-2.1`](https://huggingface.co/Qwen/Qwen-Image-2.1) | Qwen Research License |
| Qwen-Image-2.1-Turbo | [`Qwen/Qwen-Image-2.1-Turbo`](https://huggingface.co/Qwen/Qwen-Image-2.1-Turbo) | Qwen Research License |
| GGUF 版（既定の DiT と、指定したときの text encoder。Turbo 版） | [`yasutoshi-lab/Qwen-Image-2.1-Turbo-GGUF`](https://huggingface.co/yasutoshi-lab/Qwen-Image-2.1-Turbo-GGUF)（`download.sh` が取得。本プロジェクトで公式版を量子化したもの） | Qwen Research License |
| GGUF 版（UC 版。`QWEN_MODEL=uc`） | `abenzerps/Qwen-Image-2.1-Uncensored-Quantized`（`download.sh` が取得） | Qwen Research License（第三者による再配布版） |

## 要点

条文の要約で、条文そのものではない。使う前に条文を読むこと。

- **非商用に限る（第 2 条）。** モデル（Materials）を使い・複製し・改変し・配布できるのは、非商用（研究・評価目的）に限られる。
  商用で使うには、Qwen（Hangzhou Tongyi Laboratory Technology Co., Ltd.）から別途ライセンスを受ける必要がある。問い合わせ先は条文の第 2 条 b 項にある
- **生成物も商用目的では作れない・使えない（このリポジトリの解釈）。** 条文が非商用に限っているのはモデルの利用で、生成物そのものの扱いは直接は書かれていない。
  ただし、生成画像・編集画像・画像の説明文・プロンプトの訳文は、どれもモデルを使って作るので、商用目的で作ることはモデルの商用利用にあたる、と読んでいる
- **再配布するとき（第 3 条）。** モデルやその派生物を配布するときは、受け取る人に条文の写しを渡し、変更したファイルにはその旨を示し、条文が定める帰属表示を残す
- **AI モデルの学習に使うとき（第 4 条 b 項）。** モデルや生成物を使って AI モデルを作り・学習・改良して配布する場合は、「Built with Qwen」か「Improved using Qwen」を目立つように表示する
- **名前に「Qwen」を使うとき（第 4 条 c 項）。** 派生物や製品の主たる名前・識別子に「Qwen」を使ってはならない（説明的な使い方は認められている）。
  このリポジトリの名前 `Atelier-with-Qwen` は、主たる名前を `Atelier` とし、Qwen を「with Qwen」の説明的な使い方に留めている。
  また、Qwen の商標などを使う許諾は与えられていない（第 5 条 b 項）
- **保証は無い（第 6 条）。** モデルとその出力は現状のまま提供され、安全性・安定性は保証されない

## 注意

ここに書いたことは、このリポジトリの作者の読み方で、法的な助言ではない。商用で使えるか、自分の使い方が条文に沿うかは、条文を読み、必要なら専門家（法務）に相談する。
条文は改訂されることがある（確認したのは 2026-11-09、条文の Release Date は 2026-09-20）。
