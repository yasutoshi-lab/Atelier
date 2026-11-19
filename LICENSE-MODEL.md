# モデルと生成物のライセンス

このリポジトリには、コードのライセンスと、モデルごとのライセンスが関わる。

| 対象 | ライセンス | 商用利用 | 利用できる地域 |
|---|---|---|---|
| このリポジトリのコード・文書 | [Apache License 2.0](LICENSE) | できる（Apache-2.0 の条件に従う） | 制限なし |
| Qwen-Image-2.1 系のモデルと、その生成物 | [Qwen Research License Agreement](https://huggingface.co/Qwen/Qwen-Image-2.1-Turbo/blob/main/LICENSE) | **できない**（研究・評価目的に限る） | 条文上の制限なし |
| MiniMax-H3-Image 系のモデル（対応中、#88） | [MiniMax-H3-Image Community License Agreement](https://huggingface.co/MiniMaxAI/MiniMax-H3-Image/blob/main/LICENSE) | 条件付きでできる（下記。第三者向けの Hosted Service などは書面の許可が要る） | **EU・英国・韓国・米国を除く** |
| MiniMax-H3 系のモデル（動画＋音声。#160） | [MiniMax H3 Community License Agreement](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE)（画像版とは別の文書） | 条件付きでできる（下記。年間売上 2,000 万米ドル超は書面の許可が要る） | **EU・英国・韓国・米国を除く** |

このリポジトリはモデルの重みを含まない。`scripts/download.sh` が各配布元から取得し、利用者は配布元の条件に従う。
どちらのモデルを使うかで条件が変わるので、使うモデルの節を読むこと。

- [Qwen-Image-2.1（Qwen Research License）](#qwen-image-21qwen-research-license)
- [MiniMax-H3-Image（MiniMax-H3-Image Community License）](#minimax-h3-imageminimax-h3-image-community-license)
- [MiniMax-H3（MiniMax H3 Community License）](#minimax-h3minimax-h3-community-license)

## Qwen-Image-2.1（Qwen Research License）

### 対象のモデル

| モデル | 取得元 | ライセンス（モデルカード上の表記） |
|---|---|---|
| Qwen-Image-2.1（text encoder・VAE を使う） | [`Qwen/Qwen-Image-2.1`](https://huggingface.co/Qwen/Qwen-Image-2.1) | Qwen Research License |
| Qwen-Image-2.1-Turbo | [`Qwen/Qwen-Image-2.1-Turbo`](https://huggingface.co/Qwen/Qwen-Image-2.1-Turbo) | Qwen Research License |
| GGUF 版（既定の DiT と、指定したときの text encoder。Turbo 版） | [`yasutoshi-lab/Qwen-Image-2.1-Turbo-GGUF`](https://huggingface.co/yasutoshi-lab/Qwen-Image-2.1-Turbo-GGUF)（`download.sh` が取得。本プロジェクトで公式版を量子化したもの） | Qwen Research License |
| GGUF 版（UC 版。`QWEN_MODEL=uc`） | `abenzerps/Qwen-Image-2.1-Uncensored-Quantized`（`download.sh` が取得） | Qwen Research License（第三者による再配布版） |

### 要点

条文の要約で、条文そのものではない。使う前に条文を読むこと。

- **非商用に限る（第 2 条）。** モデル（Materials）を使い・複製し・改変し・配布できるのは、非商用（研究・評価目的）に限られる。
  商用で使うには、Qwen（Hangzhou Tongyi Laboratory Technology Co., Ltd.）から別途ライセンスを受ける必要がある。問い合わせ先は条文の第 2 条 b 項にある
- **生成物も商用目的では作れない・使えない（このリポジトリの解釈）。** 条文が非商用に限っているのはモデルの利用で、生成物そのものの扱いは直接は書かれていない。
  ただし、生成画像・編集画像・画像の説明文・プロンプトの訳文は、どれもモデルを使って作るので、商用目的で作ることはモデルの商用利用にあたる、と読んでいる
- **再配布するとき（第 3 条）。** モデルやその派生物を配布するときは、受け取る人に条文の写しを渡し、変更したファイルにはその旨を示し、条文が定める帰属表示を残す
- **AI モデルの学習に使うとき（第 4 条 b 項）。** モデルや生成物を使って AI モデルを作り・学習・改良して配布する場合は、「Built with Qwen」か「Improved using Qwen」を目立つように表示する
- **名前に「Qwen」を使うとき（第 4 条 c 項）。** 派生物や製品の主たる名前・識別子に「Qwen」を使ってはならない（説明的な使い方は認められている）。
  このリポジトリの名前 `Atelier` には「Qwen」を含めていない（#93 で `Atelier-with-Qwen` から改名した）。
  また、Qwen の商標などを使う許諾は与えられていない（第 5 条 b 項）
- **保証は無い（第 6 条）。** モデルとその出力は現状のまま提供され、安全性・安定性は保証されない

条文は改訂されることがある（確認したのは 2026-11-09、条文の Release Date は 2026-09-20）。

## MiniMax-H3-Image（MiniMax-H3-Image Community License）

アプリから MiniMax-H3-Image を使えるようにする作業は進行中（#88）。量子化セットは公開済み。

### 対象のモデル

| モデル | 取得元 | ライセンス（モデルカード上の表記） |
|---|---|---|
| MiniMax-H3-Image（DiT・text encoder・VAE） | [`MiniMaxAI/MiniMax-H3-Image`](https://huggingface.co/MiniMaxAI/MiniMax-H3-Image) | MiniMax-H3-Image Community License Agreement |
| GGUF 版（DiT・text encoder・mmproj。VAE は公式のまま同梱） | [`yasutoshi-lab/MiniMax-H3-Image-GGUF`](https://huggingface.co/yasutoshi-lab/MiniMax-H3-Image-GGUF)（本プロジェクトで公式版を量子化したもの。#89） | MiniMax-H3-Image Community License Agreement |

GGUF 版のリポジトリには、第 III 条に沿って、条文の写し（`LICENSE`、公式と同じ文面）、所定の文面の `NOTICE`、元のモデルから変更した点の表示（README の「元のモデルから変更した点」）を置いている。

### 要点

条文の要約で、条文そのものではない。使う前に[条文](https://huggingface.co/MiniMaxAI/MiniMax-H3-Image/blob/main/LICENSE)を読むこと。

- **利用できる地域（第 I 条 3・5 項、第 II 条、第 V 条 4 項）。** 許諾は「Applicable Territory」（全世界から EU・英国・韓国・米国を除いた地域）に限られる。
  この 4 地域では、モデル・派生物・生成物を使うこと、複製・改変・配布・表示することが、この契約では認められていない。
  4 地域で使いたい場合は、MiniMax に個別のライセンスを問い合わせる（第 II 条）
- **配布するとき（第 III 条）。** 配布できるのも利用できる地域の中だけ。受け取る人と、関連する製品・サービスを使う人に条文の写しを渡す。
  変更したファイルにはその旨を目立つように示す。Hosted Service 以外で配布するときは、次の文面の `NOTICE` を付ける。

  > MiniMax-H3-Image is licensed under the MiniMax-H3-Image Community License Agreement, Copyright © 2026 MiniMax. All Rights Reserved.

  「Powered by MiniMax-H3-Image」の表示や、生成物に AI 生成であることの識別子を付けることは推奨されている（義務ではない）
- **書面の許可が要る場合（第 IV 条 1 項）。** 次のどちらかにあたるときは、事前に MiniMax の書面の許可を得る（[申請フォーム](https://platform.minimax.io/console/license)）。
  - 自分と関連会社の年間売上が 100 万米ドルを超える
  - 第三者に Hosted Service を提供する。Hosted Service は、モデルを動かしてその機能を API・Web などで第三者に使わせるサービス（第 I 条 8 項）。
    第三者は、自分（または MiniMax）と共通の支配下にない人・法人（第 I 条 13 項）
- **商用の製品・サービスでの表示（第 IV 条 2 項）。** UI に「MiniMax-H3-Image」と目立つように表示する
- **利用の制限（第 V 条・別紙 A）。**
  - 法令と Acceptable Use Policy（別紙 A、20 項目）に従う。たとえば、生成物を公の場に出すときに機械生成であることを明示しないこと（12 項）、本人の同意がないなりすまし（13 項）、軍事目的（19 項）は禁じられている
  - モデルや製品・サービスを使わせる前に、第 V 条と別紙 A と同等以上の利用条件に同意させ、その制限があることを知らせる（第 V 条 2 項）
  - 第三者が生成できる製品・サービスを提供するときは、違反する利用・生成物を防ぐ技術的・組織的な対策を設けて保ち、違反を報告できる窓口を置き、報告を受けたら調べて対処する（第 V 条 5 項）
  - モデルや生成物を、MiniMax-H3-Image とその派生物以外の AI モデルの改良に使ってはならない（第 V 条 3 項）
- **生成物（第 VI 条 4 項）。** MiniMax は生成物に権利を主張しない。生成物とその利用の責任は、利用者が負う
- **名前と商標（第 VI 条 2 項）。** MiniMax の名前・マークは、モデルを説明・配布するのに通常必要な範囲でしか使えない
- **保証は無い（第 VII 条）。** モデルと生成物は現状のまま提供される
- **準拠法（第 IX 条）。** 香港の法律に従い、香港の裁判所が専属管轄を持つ

条文は改訂されることがある（確認したのは 2026-11-16、条文の日付は 2026-11-10。取得元のコミットは `5f90473`）。

### このアプリでの扱い（未決）

このアプリは、1 台の PC で動かして、同じ LAN の複数人がブラウザから使う作りになっている。MiniMax-H3-Image で使うときに次の点がどう扱われるかは、条文だけでは決めきれていない。
アプリの表示（初回登録の同意・モデル名の表示など）は、確認の結果に合わせて #92 で直す。

- 同じ組織の中の人に使わせることが「第三者への Hosted Service」にあたるか。あたる場合は、第 IV 条 1 項の書面の許可が要る
- 初回登録の同意（今は Qwen の非商用と、生成物の責任）に、第 V 条と別紙 A の利用条件を足す必要があるか。足すならどんな文面にするか
- 違反の報告窓口と、報告を受けたときの対処の仕組みが要るか

## MiniMax-H3（MiniMax H3 Community License）

動画（音声つき）のモデル。`--model-type minimax-video` で動かしたときに使う（#160）。
画像版（MiniMax-H3-Image）とは別の条文で、条件が一部違う（下の「画像版との違い」）。

### 対象のモデル

| モデル | 取得元 | ライセンス（モデルカード上の表記） |
|---|---|---|
| MiniMax-H3（FL2VA の設定類・同梱の VAE のコード・音声の VAE） | [`MiniMaxAI/MiniMax-H3`](https://huggingface.co/MiniMaxAI/MiniMax-H3)（リビジョン `0919fb6`） | MiniMax H3 Community License Agreement |
| GGUF 版（DiT・text encoder・mmproj・動画の VAE の重み） | [`yasutoshi-lab/MiniMax-H3-GGUF`](https://huggingface.co/yasutoshi-lab/MiniMax-H3-GGUF)（リビジョン `abf0cfd`。第三者による量子化） | MiniMax H3 Community License Agreement |

text encoder は Qwen3-VL-32B を使っており、条文の末尾に、その部分は Apache License 2.0 であると書かれている。

### 要点

条文の要約で、条文そのものではない。使う前に[条文](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE)を読むこと。

- **利用できる地域（第 I 条 3・5 項、第 II 条、第 V 条 4 項）。** 画像版と同じく、全世界から EU・英国・韓国・米国を除いた地域に限られる。
  この 4 地域では、モデル・派生物・生成物を使うこと、複製・改変・配布・表示することが、この契約では認められていない
- **配布するとき（第 III 条）。** 配布できるのは利用できる地域の中だけ。受け取る人と、関連する製品・サービスを使う人に条文の写しを渡す。
  変更したファイルにはその旨を目立つように示す。Hosted Service 以外で配布するときは、次の文面の `NOTICE` を付ける。

  > MiniMax H3 is licensed under the MiniMax H3 Community License Agreement, Copyright © 2026 MiniMax. All Rights Reserved.

  「Powered by MiniMax H3」の表示、生成物への AI 生成の識別子、使った経験の公開は推奨されている（義務ではない）
- **書面の許可が要る場合（第 IV 条 1 項）。** 商用の製品・サービスの年間売上が 2,000 万米ドルを超えるときは、事前に MiniMax の書面の許可を得る
  （api@minimax.io に、件名「MiniMax H3 licensing - authorization request」で連絡する）
- **商用の製品・サービスでの表示（第 IV 条 2 項）。** UI に「MiniMax H3」と目立つように表示する
- **利用の制限（第 V 条・別紙 A）。** 画像版と同じ形の条項。
  - 法令と Acceptable Use Policy（別紙 A、20 項目）に従う。たとえば、生成物を公の場に出すときに機械生成であることを明示しないこと（12 項）、本人の同意がないなりすまし（13 項）、軍事目的（19 項）は禁じられている
  - モデルや製品・サービスを使わせる前に、第 V 条と別紙 A と同等以上の利用条件に同意させ、その制限があることを知らせる（第 V 条 2 項）
  - 第三者が生成できる製品・サービスを提供するときは、違反する利用・生成物を防ぐ対策を設けて保ち、違反を報告できる窓口を置き、報告を受けたら調べて対処する（第 V 条 5 項）
  - モデルや生成物を、MiniMax H3 とその派生物以外の AI モデルの改良に使ってはならない（第 V 条 3 項）
- **生成物（第 VI 条 4 項）。** MiniMax は生成物に権利を主張しない。生成物とその利用の責任は、利用者が負う
- **保証は無い（第 VII 条）・準拠法（第 IX 条）。** 画像版と同じ（現状のまま提供、香港の法律・裁判所）

### 画像版との違い

| 項目 | MiniMax-H3-Image | MiniMax-H3（動画） |
|---|---|---|
| 書面の許可が要る売上 | 年間 100 万米ドル超（自分と関連会社） | 年間 2,000 万米ドル超（商用の製品・サービス） |
| 第三者への Hosted Service | 書面の許可が要る | 条文の第 IV 条には無い（第 V 条 5 項の対策は要る） |
| 許可の申請先 | 申請フォーム | api@minimax.io（メール） |
| UI に出す名前（商用） | MiniMax-H3-Image | MiniMax H3 |

条文は改訂されることがある（確認したのは 2026-11-19、条文の日付は 2026-08-02。取得元のコミットは `0919fb6`）。

### このアプリでの扱い

画面の下の注意書きに、動いているモデルのライセンス名（MiniMax H3 Community License）と条文へのリンクを出す。
画像版と同じく、同じ組織の中の人に使わせる形での第 V 条 2・5 項（利用条件への同意、違反の報告窓口）の扱いは、条文だけでは決めきれていない（推測で決めず、確認の結果に合わせて直す）。

## 注意

ここに書いたことは、このリポジトリの作者の読み方で、法的な助言ではない。商用で使えるか、自分の使い方が条文に沿うかは、条文を読み、必要なら専門家（法務）に相談する。
