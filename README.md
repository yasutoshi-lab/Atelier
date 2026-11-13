<img src="doc/assets/icon.svg" width="96" height="96" alt="Atelier-with-Qwen のアイコン">

# Atelier-with-Qwen

画像生成モデル「Qwen-Image-2.1」を使って、画像の生成・編集・説明文の作成・プロンプトの翻訳・作った画像の管理ができる Web アプリです。
NVIDIA GPU を 1 枚積んだ PC で動かし、同じ LAN の PC やスマートフォンのブラウザから使います。

> [!IMPORTANT]
> モデルと、モデルで作った画像・文章は **非商用（研究・評価目的）に限って** 使えます（[Qwen Research License](https://huggingface.co/Qwen/Qwen-Image-2.1-Turbo/blob/main/LICENSE)）。
> このモデルは安全フィルタを外した版で、プロンプトどおりに何でも生成します。生成物の責任は利用者が負います。詳しくは [ライセンス](#ライセンス)。

## できること

| 機能 | 内容 |
|---|---|
| 生成 | プロンプトから画像を作る。参考画像（最大 4 枚）を渡して、その雰囲気や構図に寄せることもできる |
| 編集 | 作った画像を指示どおりに直す。直す場所はブラシで囲んで指定できる |
| 説明 | 画像の内容を文章にする |
| 翻訳 | 日本語のプロンプトを英語に、英語を日本語に訳す |
| ライブラリ | 作った画像をプロンプト・期間・お気に入りなどで探して見返す。同じ条件で作り直すこともできる |
| 複数人での利用 | GitHub か、メールアドレスとパスワードでログインする。ジョブは順番待ちの列に並び、画像は人ごとに分かれる |

## 動作要件

- Linux（x86_64 / aarch64）
- NVIDIA GPU（VRAM 8 GB 以上）と、CUDA 12.0 以上に対応したドライバ
- RAM 32 GB 以上、ディスクの空き 40 GB ほど（大半はモデル）
- [uv](https://docs.astral.sh/uv/)、Node 24 と pnpm 11（`corepack enable pnpm` で入る）、Docker と Compose v2

## クイックスタート

### 1. モデルを用意して画像生成のサーバーを起動する

```bash
git clone <このリポジトリ> Atelier-with-Qwen && cd Atelier-with-Qwen
./setup.sh --background
```

`setup.sh` が PC の GPU とメモリに合うモデルを選んでダウンロードし、画像生成のサーバーを起動します。
初回のダウンロードは 22〜32 GB あり、始める前に容量を表示して確認を求めます。2 回目以降は起動だけです。
サーバーは裏で動き続けるので、そのまま次の手順に進みます。

### 2. ログインの方法を決める

ログインの方法は 2 つあり、両方を併用することもできます。

| 方法 | 用意するもの | 最初の管理者 |
|---|---|---|
| GitHub | GitHub の OAuth App（下記） | `.env` の `ADMIN_GITHUB_LOGIN` に書いた人が、初回のログインで管理者になる |
| メールアドレスとパスワード | なし | `pnpm user:create` で作る（手順 4） |

GitHub を使わないときは、手順 3 に進みます。GitHub を使うときは、GitHub の Settings → Developer settings → OAuth Apps → New OAuth App で、次のように OAuth App を作ります。

| 欄 | 値 |
|---|---|
| Homepage URL | `http://localhost:3000` |
| Authorization callback URL | `http://localhost:3000/api/auth/github/callback` |

作ったら「Generate a new client secret」を押し、Client ID と Client Secret を控えます。Secret はこのときしか表示されません。

### 3. `.env` を書く

```bash
cp .env.example .env
openssl rand -hex 32    # 出た値を SESSION_SECRET に貼る
```

| 変数 | 書くこと |
|---|---|
| `SESSION_SECRET` | 上で出した値（ログイン状態を守る鍵） |
| `GITHUB_CLIENT_ID` / `GITHUB_CLIENT_SECRET` | 手順 2 で控えた値（GitHub を使うときだけ） |
| `ADMIN_GITHUB_LOGIN` | 自分の GitHub のユーザー名。この人が管理者になる（GitHub を使うときだけ） |

### 4. 起動する

```bash
pnpm install
pnpm user:create --email you@example.com --name 管理者 --role admin   # メールアドレスとパスワードで入るときだけ
pnpm start:local
```

`pnpm user:create` はパスワードを 2 回たずねます（12 文字以上）。
GitHub を使わないときは、このコマンドで最初の管理者を作ります。

`http://localhost:3000` を開き、「GitHub で続ける」か、メールアドレスとパスワードでログインします。止めるときは Ctrl-C です。

#### `pnpm user:create` のオプション

| オプション | 内容 |
|---|---|
| `--email` | ログインに使うメールアドレス（必須） |
| `--name` | 表示名。省くとメールアドレスの `@` より前 |
| `--role admin` | 管理者にする。省くと一般の利用者 |
| `--must-change` | 次のログインでパスワードの変更を求める。ほかの人の分を作って渡すときに使う |
| `--update` | 同じメールアドレスの利用者がいれば、パスワードを上書きし、無効化を解く。`--role` を省けば役割は変えない。パスワードを忘れた管理者の復旧にも使える |
| `--password-stdin` | パスワードを標準入力の 1 行目から読む（端末が無いとき） |
| `--env dev` | `pnpm start:dev` の DB に作る。省くと `pnpm start:local` の DB |

DB のコンテナが止まっていれば起こし、マイグレーションしてから作ります。DB のコンテナは起こしたままにします。
`pnpm start:container` の DB に作る方法は [導入とトラブル対処](doc/setup.md#最初の管理者とログインできる人) にあります。

### ほかの PC やスマートフォンから開くとき

`http://<この PC の IP>:3000` で開けます。その場合は、GitHub でログインしたあとに戻ってくる URL を、開く URL にそろえます。

1. OAuth App の Authorization callback URL を `http://<この PC の IP>:3000/api/auth/github/callback` に変える
2. `.env` に同じ値を `GITHUB_REDIRECT_URL=` として書き足し、`pnpm start:local` を起動し直す

ほかの人にも使ってもらうときは、画面の「管理」→「ログインできる人」で GitHub のユーザー名を足すか、招待リンクを渡します。
GitHub を使わない人の分は、`pnpm user:create --email <その人のメール> --must-change` で作り、パスワードを伝えます。
GitHub で登録した人も、「アカウント」でパスワードを設定すれば、メールアドレスとパスワードで入れます。

### PC の起動時に自動で起動するとき（Linux）

画像生成のサーバーと Web アプリを systemd のサービスにできます。停電などで PC が再起動しても、ログインを待たずに起動します。sudo の権限が要ります。

```bash
scripts/service.sh install --now   # 手順 1 と 4 で起動したものは、先に止めておく
```

止める・状態を見る・やめる方法は [導入とトラブル対処](doc/setup.md#起動時に自動で起動する) にあります。

## 文書

- [使い方](doc/usage.md) — 画面ごとの使い方
- [導入とトラブル対処](doc/setup.md) — ポートの変更、コンテナで動かす方法、起動時の自動起動、うまく動かないとき
- [仕組み](doc/how-it-works.md) — モデルの選び方、メモリの使い方、実測
- [自作 GGUF の量子化と計測](doc/quant-gguf.md) — DiT と TE の量子化の組み合わせごとの速さ・画質・VRAM・RAM

## ライセンス

| 対象 | ライセンス | 商用利用 |
|---|---|---|
| このリポジトリのコード・文書 | [Apache License 2.0](LICENSE) | できる |
| モデルと、モデルで作った画像・文章 | [Qwen Research License](https://huggingface.co/Qwen/Qwen-Image-2.1-Turbo/blob/main/LICENSE) | できない（研究・評価目的に限る） |

モデルの重みはこのリポジトリに含まれず、`setup.sh` が配布元から取得します。
実在の人物や他者の著作物に関わる生成、住んでいる国・地域の法令に触れうる生成はしないでください。
要点は [LICENSE-MODEL.md](LICENSE-MODEL.md) にまとめています。商用で使えるかどうかは条文を確かめ、必要に応じて専門家に相談してください。
