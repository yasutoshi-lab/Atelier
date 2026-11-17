# アプリケーション化の設計（#34）

- 作成日: 2026-11-09
- 対象: issue #34「Next.js・FastAPI・PostgreSQL・vLLM の構成でアプリケーション化し、pnpm で 3 通りの起動を用意する」
- 前提: 画面と機能の要件は [ui-requirements.md](ui-requirements.md)（#33）、画面の見た目は [mocks/](mocks/README.md) が正。この文書は、それを動かす Backend・DB・起動方法を決める
- 読み方: 1〜3 節で全体を、4〜8 節で各層を、9〜11 節で起動・運用・テストを決める。実装の順番は [app-implementation-plan.md](app-implementation-plan.md)

## 1. 目的と範囲

**やること**

- Gradio の Web UI（`scripts/webui.py`）を、Next.js の画面 ＋ FastAPI の Backend ＋ PostgreSQL に置き換える
- 生成・編集・説明・翻訳を**ジョブ**として受け付け、待ち行列・進み具合・結果を Backend が持つ
- 生成物（画像・プロンプト・条件・説明文・訳文）を利用者ごとに DB に残し、画面から探して再利用できるようにする
- GitHub アカウントとパスワードでのログイン、セッション管理、管理者の画面（#33 の 4 節）
- `pnpm start:dev` / `pnpm start:local` / `pnpm start:container` の 3 通りで起動できるようにする

**やらないこと（この issue では）**

- vLLM 側の変更。サーバー（`scripts/serve.sh`）と `plugin/` はそのまま使う。生成の API は今までどおり `/v1/images/generations`・`/v1/images/edits`・`/v1/images/describe`・`/v1/text/translate`
- 既定モデル（Turbo 版）・量子化・オフロード方式の選び方の変更（`scripts/autoconfig.py` をそのまま使う）
- CLI（`scripts/cli.py`・`request.py`・`generate.py`）とベンチ（`bench/`）の変更。これらは vLLM に直接つなぐ道具として残す
- 外部（インターネット）への公開。LAN と、LAN に置いた https の入口までを対象にする

**Gradio の扱い**: 新しい画面が M1 の機能（生成・編集・説明・翻訳・ライブラリ・ログイン）をそろえるまでは `scripts/webui.py` を残す。そろった時点で別 issue を立てて外す（#33 の 9 節と同じ）。#57 で外した。

## 2. 全体像

```
ブラウザ（PC・スマートフォン）
   │  http(s)://<host>:3000  Cookie（セッション）
   ▼
apps/web  Next.js 16（App Router）
   │  /api/* を FastAPI へ中継（next.config の rewrites。同一オリジンなので CORS も Cookie の調整も要らない）
   ▼
apps/api  FastAPI（uvicorn、1 プロセス）
   ├─ ジョブの待ち行列（DB の jobs 表 ＋ プロセス内の実行係 1 つ）
   ├─ PostgreSQL 17（利用者・セッション・ジョブ・画像・説明文・訳文）
   ├─ ファイル（画像の実体・縮小版・アップロード。data/ 配下）
   └─ vLLM-Omni（既存。127.0.0.1:8091）
        /v1/images/generations・/v1/images/edits・/v1/images/describe・/v1/text/translate
```

| 役割 | 技術 | 版（この端末で動作確認済みのもの） |
|---|---|---|
| Frontend | Next.js（App Router）／ React ／ TypeScript ／ pnpm | Next.js 16.4・React 19.3・pnpm 11.22・Node 24 |
| Backend | FastAPI ／ uvicorn ／ Python 3.12 ／ uv | FastAPI 0.141 系・uv 0.12.5 |
| DB | PostgreSQL ＋ pg_trgm（プロンプトの部分一致検索） | 17 |
| ORM・移行 | SQLAlchemy 2（async）＋ psycopg 3 ／ Alembic | — |
| LLM サーバー | vLLM-Omni 0.32.0（既存の `scripts/serve.sh`） | — |
| コンテナ | Docker Compose ／ NVIDIA Container Toolkit | Compose v5.4・Toolkit 1.20 |

**決めたこと（issue の Alternatives に対して）**

- **Backend を置く。** Next.js の API Routes から vLLM を直接呼ぶ案は採らない。参考画像の前処理（HEIC・EXIF・縮小）、印を描いた画像の合成、待ち行列、ファイルの保存はすべて Python にあり、Next.js 側に書き直すと `scripts/` と二重になる
- **DB は dev / local でもコンテナ**で用意する（`compose.yaml` の `db` サービスだけを起こす）。SQLite に切り替える案は採らない。検索（pg_trgm）・同時更新・jsonb が dev と本番で変わると、動作の確認が二重になる。WRMS（同じ作者の Next.js ＋ FastAPI 構成）と同じ考え方
- **待ち行列は Backend のプロセス内に持つ**（Redis・Celery は入れない）。GPU が 1 枚で vLLM が 1 件ずつしか処理しないので、実行係は 1 つで足りる。行列の正本は DB の `jobs` 表に置き、Backend を再起動しても待ちのジョブは残る
- **認証は最初の版から入れる**（#33 で決定済み。GitHub が主、パスワードが補助）

## 3. リポジトリ構成

issue の案に沿う。既存の `scripts/`・`plugin/`・`bench/`・`doc/` は動かさない。

```
.
├── package.json            # pnpm の入口（start:dev / start:local / start:container / test / lint）
├── pnpm-workspace.yaml     # apps/web だけを workspace に入れる
├── compose.yaml            # web / api / db / vllm（profile で起こす範囲を変える）
├── .config/                # 起動の設定（ポート・ホスト・OAuth の環境名）。config.dev.json / config.local.json / config.example.json
├── scripts/
│   ├── dev.mjs / local.mjs / container.mjs   # 3 通りの起動（Node 標準モジュールだけで書く）
│   ├── config.mjs                            # .config の読み込み・環境変数への展開
│   └── （既存の serve.sh・setup.sh・autoconfig.py・cli.py … はそのまま）
├── apps/
│   ├── web/                # Next.js（4 節）
│   └── api/                # FastAPI（5 節）
├── packages/
│   └── qwen_image_core/    # 画像の前処理・プロンプト組み立ての純粋関数（scripts と apps/api が共用。5.2 節）
├── docker/
│   ├── Dockerfile.web / Dockerfile.api / Dockerfile.vllm / Dockerfile.db
│   └── README.md
├── data/                   # Backend が書く生成物（git 追跡外。9.4 節）
├── plugin/ / bench/ / doc/ / setup.sh / requirements.txt   # 既存
└── outputs/ / logs/        # 既存（CLI と serve.sh が使う。git 追跡外）
```

- Python は `apps/api` と `packages/qwen_image_core` が `uv` のプロジェクト（`pyproject.toml`・`uv.lock`）。**vLLM の `.venv` とは別**にする。vLLM の環境は CUDA 版の PyTorch を含み重く、Backend はそれを要らない
- Node は `apps/web` だけが依存を持つ。ルートの `package.json` は起動スクリプトの入口で、依存を持たない（WRMS と同じ）

## 4. Frontend（apps/web）

### 4.1 技術と方針

- Next.js 16（App Router）・React 19・TypeScript・pnpm。UI ライブラリは入れず、[mocks/README.md](mocks/README.md) の CSS 変数と部品をそのまま CSS Modules に起こす（会話型にしない・減らして上質に・主役は画像、という方針も同じ）
- フォントは `mocks/fonts/`（Montserrat・BIZ UDPゴシック・JetBrains Mono。OFL 1.1）を `apps/web/src/font/` に置いて `next/font/local` で配信する。ビルド時も実行時も外へ出ない
- 状態は小さく持つ。サーバーの状態・待ち行列・ジョブは **SWR で取得し、ジョブの進み具合は SSE**（`GET /api/jobs/events`）で受ける。SSE が切れたら 5 秒ごとのポーリングに落とす
- 画面に戻ったとき（`visibilitychange`・`pageshow`・`online`）は SSE をつなぎ直し、手元で待ち・実行中のジョブを 1 件ずつ読み直す。スマートフォンはバックグラウンドの間に通信を止め、戻っても SSE が切れたことに気づかないことがあり、接続時に送るのは待ち・実行中のジョブだけなので、離れている間に終わったジョブを取りこぼすため（#145）。ライブラリと履歴の一覧は、開き直したとき・ジョブが終わったとき・画面に戻ったときに読み直す。モバイルのヘッダーには手で読み直すボタンを置く（ホーム画面に追加したアプリには再読み込みが無い）
- 入力中のプロンプト・参考画像の一覧・条件は `localStorage` に残す（#33 の 4.5 節）。参考画像の実体は IndexedDB に置く（`localStorage` は 5 MB で足りない）
- アクセシビリティは #33 の 6.3 節（WCAG 2.2 AA、`role="status"` / `role="alert"`、色だけで伝えない）

### 4.2 画面とパス

#33 の 3.1 節と同じ。`app/` の構成:

| パス | ファイル | 備考 |
|---|---|---|
| `/login` `/signup` `/invite/[code]` `/password/forgot` `/password/reset/[token]` | `app/(auth)/…` | 1 段組み。ログイン不要 |
| `/` `/edit` `/describe` `/jobs` `/library` `/account` `/settings` | `app/(app)/…` | 左のアイコン列（PC）・下のタブバー（モバイル）付き。未ログインなら `/login?next=` へ |
| `/admin` | `app/(app)/admin/…` | 管理者だけ。利用者・待ち行列・使用量と上限・サーバー・GitHub 連携のタブ |

- ログインの要否は **Next.js の `middleware`** でセッション Cookie の有無だけを見て振り分け、本物の判定は Backend が行う（Cookie があっても期限切れなら API が 401 を返し、画面がログインへ送る）
- 画像は `<img src="/api/images/{id}/thumb">` のように Backend から取る。Next.js の Image Optimization は使わない（Backend が縮小版を作る）

### 4.3 Backend との接続

- `next.config.ts` の `rewrites` で `/api/:path*` → `${API_ORIGIN}/api/:path*`。ブラウザから見える URL は常に自分のオリジンなので、Cookie は `SameSite=Lax` のままで送られる
- SSE（`/api/jobs/events`）も同じ経路で中継する。中継で途切れる環境なら、`NEXT_PUBLIC_API_ORIGIN` を設定して直接つなぐ（その場合は Backend の CORS に許可するオリジンを足す）
- サーバー側（RSC・Route Handler）から Backend を呼ぶときは `API_ORIGIN` を直接使い、ブラウザの Cookie を転送する

## 5. Backend（apps/api）

### 5.1 技術と構成

```
apps/api/
├── pyproject.toml / uv.lock
├── alembic.ini
└── app/
    ├── main.py            # FastAPI の組み立て。起動時に実行係（worker）を起こす
    ├── config.py          # 環境変数の読み込み（5.6 節）。足りなければ起動で落とす
    ├── router/            # HTTP の口。auth / me / jobs / images / library / admin / server / settings
    ├── service/           # 業務の手順（ジョブの受付・ログインの判定・ライブラリの検索）
    ├── worker/            # 待ち行列の実行係（5.3 節）と vLLM のクライアント（5.2 節）
    ├── db/                # SQLAlchemy のモデル・セッション・Alembic のリビジョン
    ├── files/             # data/ への保存・縮小版・パスの決まり（9.4 節）
    └── core/              # セッション・パスワード・GitHub OAuth・メール
```

- 依存: `fastapi`・`uvicorn[standard]`・`python-multipart`・`sqlalchemy[asyncio]`・`psycopg[binary,pool]`・`alembic`・`argon2-cffi`・`uuid-utils`（UUIDv7）・`httpx`（vLLM と GitHub へ）・`pillow`・`pillow-heif`・`sse-starlette`。dev: `pytest`・`pytest-asyncio`・`pytest-xdist`・`ruff`・`respx`（httpx のモック）
- 1 リクエスト ＝ 1 トランザクション。主キーは UUIDv7（時刻順に並ぶ）。時刻は `timestamptz`

### 5.2 vLLM の呼び出しと共用の純粋関数

- `scripts/imagegen.py`・`imageedit.py` の**純粋関数**を `packages/qwen_image_core/` へ移し、`scripts/` と `apps/api` の両方から使う。移すのは次のもの: `normalize_image`（HEIC・EXIF・PNG/JPEG/WEBP の素通し）、`auto_size` / `resolve_size` / `parse_size`、`pick_seed`、`has_japanese`、`build_prompt` / `mark_hint` / `edit_size` / `strokes_alpha` / `same_pixels`、定数（`MAX_REF_IMAGES`・`AUTO_AREA`・`MARK_SUFFIX` ほか）
  - `scripts/` 側は `from qwen_image_core import …` に置き換え、動作は変えない。移す前後で同じ入力に同じ出力を返すことをテストで確かめる
  - `.venv`（vLLM 側）には `-e ./packages/qwen_image_core` を `requirements.txt` に足して入れる（`plugin/` と同じやり方）
- vLLM への HTTP は `apps/api/app/worker/vllm_client.py` に書く（httpx、非同期）。送る形は `scripts/imagegen.py` の `request_image` / `request_description` / `request_translation` と同じ（JSON と multipart の組み立て）。**同時に 1 件**しか送らない（5.3 節）
- vLLM の状態は `GET /health` と `logs/server.json`（`scripts/server_info.py` と同じ読み方）で判定し、`ready / loading / stopped` を返す。コンテナ起動では `server.json` が無いので、`/health` と `/v1/models` だけで判定する

### 5.3 ジョブと待ち行列

| 項目 | 決めごと |
|---|---|
| 種類 | `generate`（n 枚）・`edit`・`describe`・`translate` |
| 正本 | `jobs` 表（6 節）。状態は `queued → running → done / failed / cancelled` |
| 実行係 | Backend のプロセス内に **1 つ**（asyncio のタスク）。`queued` を `created_at` 順に 1 件ずつ取り、vLLM へ送る。GPU が 1 枚・vLLM が `--max-num-seqs 1` なので並列にしない |
| 1 枚ずつ | `generate` の n 枚は、vLLM へ **1 枚ずつ n 回**送る（シードを 1 枚ずつ記録するため。`webui.py` と同じ）。1 枚終わるごとに `progress`（done / total）を更新し、画像を保存して通知する |
| 取り消し | `queued` なら即時に `cancelled`。`running` なら「取り消し要求」を立て、いま vLLM に送っている 1 枚が終わった時点で止める（vLLM には中断の API が無い。#33 の 5.2 節と同じ文言を画面に出す） |
| 再起動 | 起動時に `running` のジョブを `failed`（理由 `server_restart`）にし、`queued` はそのまま続ける |
| 目安の時間 | 同じ種類・同じサイズ・同じ参考画像の枚数の、直近 20 件の中央値（`jobs.seconds`）。無ければ既定値（生成 20 秒／枚、編集 20 秒、説明 60 秒、翻訳 10 秒） |
| 通知 | `GET /api/jobs/events`（SSE）。イベントは `queue`（行列の変化）・`job`（自分のジョブの状態・進み具合）・`partial`（書いている途中の説明文。`{job_id, text}` で途中の全文。訳文の途中経過は M2）。プロセス内の pub/sub で配り、接続時に現在の状態を 1 度送る |
| 失敗の理由 | `vram`（HTTP 507 か CUDA OOM の文言）・`timeout`・`server_stopped`（接続不可）・`server_restart`・`invalid`（入力の検証）・`unknown`。画面の文言は理由ごとに固定 |
| 使用量 | ジョブの完了時に `images` の件数を数える。上限（M2）は `users.daily_limit` / `weekly_limit` と `settings` の既定値 |
| タイムアウト | 1 枚あたり 30 分（`scripts/cli.py` と同じ既定）。説明文は 5 分、翻訳は 2 分 |

同じ利用者が同時に出せるジョブの数は 5 件まで（`queued` ＋ `running`）。超えたら 429 で断り、画面は「待ち行列に 5 件あります」と出す。

### 5.4 認証とセッション

#33 の 4 節を Backend に落とす。

| 項目 | 決めごと |
|---|---|
| GitHub OAuth | 認可コードフロー。`GET /api/auth/github/start` が `state`（署名付き・10 分）を Cookie に置いて github.com へ送る。`GET /api/auth/github/callback` で `state` を照合し、`httpx` で `access_token` → `/user` → `/user/emails` を取り、**トークンは保存しない**。スコープは `read:user user:email`（Organization で制限するときだけ `read:org`） |
| ログインできる人 | `allowlist`（GitHub のユーザー名）・`invites`（コード・期限・残り回数）・`settings.github_org`（Organization／Team。所属は `GET /orgs/{org}/members/{user}` で確かめる。`read:org` が要る）の **いずれか**に当たれば可。どれにも無ければ `not_registered` を返し、画面はユーザー名つきで「登録されていません」を出す |
| 初回登録 | `callback` が未登録なら、GitHub の情報（id・login・name・avatar・確認済みメール）を**署名付きの一時 Cookie（10 分）**に置いて `/signup` へ送る。`POST /api/auth/signup` で表示名・メール・同意（2 つ）を受け、`users` に作る |
| 最初の管理者 | 環境変数 `ADMIN_GITHUB_LOGIN` のユーザー名で初回登録した人を `admin` にする。許可一覧が空のときは、この人だけログインできる |
| パスワード | Argon2id（`argon2-cffi` の既定）。12 文字以上。`POST /api/auth/login`（メール＋パスワード）。失敗は 401 で文言は 1 種類。同じメール宛て 10 回失敗で 15 分止める（`login_failures`）。止まっていることは返さない（WRMS と同じ） |
| セッション | `sessions` 表 ＋ `HttpOnly; SameSite=Lax` の Cookie `atelier_session`（ランダム 32 バイトの id。DB には SHA-256 を置く）。通常 12 時間（最後の操作から）、「このブラウザで保つ」で 30 日。`Secure` は `COOKIE_SECURE=1`（本番）のときだけ。期限 5 分前を `GET /api/me` の `session.expires_at` で画面に伝え、`POST /api/auth/extend` で延ばす（延ばすときに許可一覧・無効化を確かめ直す） |
| 本人確認のやり直し | セッションの一括取り消し・GitHub 連携の解除・パスワードの変更の前に、`sessions.reauth_at` が 5 分以内でなければ 403 `reauth_required`。GitHub の人は `/api/auth/github/start?reauth=1`、パスワードの人は `POST /api/auth/reauth` |
| ログアウト | `POST /api/auth/logout`。そのセッションだけ消す。GitHub からは出ない |
| パスワードの再設定 | `POST /api/auth/password/forgot`（応答は登録の有無で変えない）→ `password_reset_tokens`（1 時間・1 回）→ `POST /api/auth/password/reset`。メールの送り方は `MAIL_PROVIDER=none|smtp`。`none` のときは画面が「管理者に連絡」を出し、管理者は `/api/admin/users/{id}/password-reset` で一時パスワードを発行する（画面に 1 度だけ出す） |
| 役割 | `user` / `admin`。管理者の口は `require_admin` で守る |
| CSRF | Cookie が `SameSite=Lax` なので、状態を変える口は `Origin`（無ければ `Referer`）が自分のオリジン（`ALLOWED_ORIGINS`）と一致することを確かめる |

### 5.5 画像とファイル

- 受け取る画像は `qwen_image_core.normalize_image` で PNG/JPEG/WEBP に正規化（HEIC は JPEG に、EXIF の回転は適用）し、SHA-256 で名前を付けて `data/uploads/` に置く。同じ内容は 1 つだけ持つ（`images` 表の `sha256` が一意）
- 生成・編集の結果は PNG のまま `data/images/<yyyy>/<mm>/<uuid>.png`。縮小版（長辺 512 の WEBP）を `data/thumbs/<uuid>.webp` に作る
- 編集の「印」は、ブラウザのキャンバスから **ストロークだけの透過 PNG** を受け取り、Backend が元画像に合成して vLLM へ送る（`qwen_image_core.strokes_alpha` と `prepare_edit` の手順）。印の PNG も `data/marks/` に残す（ライブラリで「印を見せる」に使う）
- 大きさの上限: アップロード 1 枚 20 MB・4 枚まで。説明文に渡す画像は 1024×1024 相当に縮める（いまの `describe.py` と同じ）
- 配信: `GET /api/images/{id}/file`・`/thumb`。**自分の画像だけ**（管理者も他人の画像は見ない。待ち行列の表示は種類と目安だけ）。`Content-Disposition` でダウンロードの名前を付ける
- 削除は論理削除（`images.deleted_at`）。30 日後に実体を消すのは M2

### 5.6 設定（環境変数）

| 変数 | 既定 | 内容 |
|---|---|---|
| `DATABASE_URL` | （必須） | `postgresql+psycopg://atelier:…@127.0.0.1:5432/atelier` |
| `VLLM_URL` | `http://127.0.0.1:8091` | vLLM-Omni。コンテナでは `http://vllm:8091` |
| `VLLM_INFO_FILE` | `../../logs/server.json` | `serve.sh` が書く構成。無ければ `/health` だけで判定 |
| `DATA_DIR` | `../../data` | 生成物の置き場所 |
| `SESSION_SECRET` | （必須） | Cookie と一時トークンの署名鍵（32 バイト以上） |
| `COOKIE_SECURE` | `0` | 本番（https）で `1` |
| `ALLOWED_ORIGINS` | `http://localhost:3000` | 画面のオリジン（複数はカンマ区切り。開発の IP 指定もここに書く） |
| `GITHUB_CLIENT_ID` / `GITHUB_CLIENT_SECRET` | （GitHub を使うなら必須） | OAuth App。開発用と本番用で別の App（#33 の 4.9 節） |
| `GITHUB_REDIRECT_URL` | `${ALLOWED_ORIGINS[0]}/api/auth/github/callback` | OAuth App に登録したコールバック URL と一致させる |
| `GITHUB_ORG` | （空） | Organization／Team で制限するとき |
| `ADMIN_GITHUB_LOGIN` | （空） | 最初の管理者 |
| `MAIL_PROVIDER` | `none` | `none` / `smtp`。`smtp` なら `MAIL_SMTP_HOST` / `PORT` / `USER` / `PASSWORD` / `FROM` |
| `SESSION_IDLE_HOURS` / `SESSION_REMEMBER_DAYS` | `12` / `30` | セッションの長さ |
| `MAX_QUEUED_PER_USER` | `5` | 同時に出せるジョブの数 |

秘密（`SESSION_SECRET`・`GITHUB_CLIENT_SECRET`・DB のパスワード・SMTP）は `.env`（git 追跡外）に置く。`.config/*.json` にはポートとホストと環境名だけを書く。

## 6. DB（PostgreSQL）

拡張: `pg_trgm`（プロンプトの部分一致）。主キーはすべて `uuid`（UUIDv7）。`created_at` / `updated_at` は `timestamptz`。

| 表 | 主な列 | 備考 |
|---|---|---|
| `users` | `display_name`、`email`（一意・null 可）、`role`（user/admin）、`disabled_at`、`github_id`（一意・null 可）、`github_login`、`github_avatar_url`、`password_hash`（null 可）、`password_changed_at`、`agreed_license_at`、`agreed_responsibility_at`、`daily_limit`、`weekly_limit`、`settings`（jsonb。テーマ・既定値・通知） | GitHub だけ・パスワードだけ・両方の 3 通り。`github_id` と `password_hash` のどちらかは必須（CHECK） |
| `sessions` | `user_id`、`token_hash`（一意）、`remember`、`expires_at`、`last_used_at`、`reauth_at`、`user_agent`、`ip`、`revoked_at` | 一覧・個別の取り消し・一括取り消し |
| `login_failures` | `email`、`failed_at` | 10 回／15 分の判定。古い行は定期に消す |
| `password_reset_tokens` | `user_id`、`token_hash`、`expires_at`、`used_at`、`issued_by`（self/admin） | 一時パスワードも同じ表（`kind`） |
| `allowlist` | `github_login`（一意）、`added_by`、`note` | 既定の許可の手段 |
| `invites` | `code_hash`（一意）、`created_by`、`expires_at`、`max_uses`、`used_count`、`revoked_at` | 招待リンク |
| `jobs` | `user_id`、`kind`、`status`、`params`（jsonb。プロンプト・訳す前の日本語・サイズ・枚数・steps・cfg・negative・seed・method・instruction・max_tokens・temperature）、`ref_image_ids`（uuid[]。渡した順）、`source_image_id`（編集の元画像）、`mark_image_id`、`progress_done`、`progress_total`、`cancel_requested_at`、`started_at`、`finished_at`、`seconds`、`error_kind`、`error_message`、`result`（jsonb。説明文・訳文・usage・peak_memory_mb） | 待ち行列の正本。`status, created_at` に索引 |
| `images` | `user_id`、`job_id`（null 可。アップロードは null）、`kind`（generated/edited/uploaded/mark）、`path`、`thumb_path`、`sha256`、`width`、`height`、`format`、`bytes`、`seed`、`index_in_job`、`seconds`、`prompt`、`prompt_ja`、`negative_prompt`、`size`、`steps`、`cfg_scale`、`edit_method`、`edit_instruction`、`parent_image_id`（編集の元。系譜）、`favorite`、`deleted_at` | ライブラリの一覧はこの表だけで出す（ジョブの条件を非正規化して持つ）。`prompt`・`prompt_ja` に `gin_trgm_ops` の索引 |
| `image_refs` | `image_id`、`ref_image_id`、`position` | 生成に渡した参考画像（順番つき） |
| `descriptions` | `image_id`、`job_id`、`prompt`、`text`、`max_tokens`、`temperature`、`truncated`、`usage`（jsonb） | 画像に紐づく説明文 |
| `translations` | `job_id`、`user_id`、`source_text`、`target`、`text`、`usage`（jsonb） | 訳文。プロンプト欄に入れたものは `images.prompt_ja` にも残る |
| `settings` | `key`（一意）、`value`（jsonb） | サーバー全体の設定（使用量の既定の上限・`github_org`・メールの許可ドメイン） |

Alembic のリビジョンは `apps/api/app/db/migrations/`。`pnpm start:*` は起動のたびに `alembic upgrade head` を流す。

## 7. API

すべて `/api/` 配下。応答は JSON。エラーは `{"error": {"kind": "...", "message": "..."}}` で、`kind` は画面の文言の鍵。

| 口 | 内容 |
|---|---|
| `GET /api/auth/github/start?next=&remember=&reauth=` ／ `GET /api/auth/github/callback` | 5.4 節 |
| `POST /api/auth/signup` ／ `POST /api/auth/login` ／ `POST /api/auth/logout` ／ `POST /api/auth/extend` ／ `POST /api/auth/reauth` | 5.4 節 |
| `POST /api/auth/password/forgot` ／ `POST /api/auth/password/reset` ／ `GET /api/auth/invite/{code}` | 5.4 節 |
| `GET /api/me` | 利用者・役割・セッション（期限）・使用量（今日・今週・上限） |
| `PATCH /api/me` ／ `POST /api/me/password` ／ `POST /api/me/github/link` ／ `DELETE /api/me/github` ／ `POST /api/me/github/refresh` | 表示名・パスワードの設定／変更・GitHub の連携／解除／情報の取り直し |
| `GET /api/me/sessions` ／ `DELETE /api/me/sessions/{id}` ／ `POST /api/me/sessions/revoke-others` ／ `POST /api/me/sessions/revoke-all` | セッション一覧と取り消し |
| `GET /api/me/settings` ／ `PUT /api/me/settings` | 設定画面（テーマ・既定値・通知） |
| `POST /api/jobs/generate`（multipart: `prompt`・`prompt_ja`・`size`・`n`・`steps`・`cfg_scale`・`negative_prompt`・`seed`・`ref_image_ids[]` か `ref_images[]`） | 生成を受け付け、`{"job": {...}, "queue": {"position": 2, "eta_seconds": 45}}` を返す |
| `POST /api/jobs/edit`（`source_image_id`・`method`・`instruction`・`instruction_ja`・`mark`（透過 PNG）・`steps`・`cfg_scale`・`seed`） | 編集 |
| `POST /api/jobs/describe`（`image_ids[]` か `images[]`・`prompt`・`max_tokens`・`temperature`） | 説明文 |
| `POST /api/jobs/translate`（`text`・`target`） | 翻訳 |
| `GET /api/jobs?status=&limit=&cursor=` ／ `GET /api/jobs/{id}` ／ `POST /api/jobs/{id}/cancel` ／ `POST /api/jobs/{id}/retry` | 自分のジョブ |
| `GET /api/jobs/queue` | サーバー全体の行列（他人のジョブは `kind` と `eta_seconds` だけ） |
| `GET /api/jobs/events` | SSE（5.3 節） |
| `POST /api/images/upload`（multipart、1〜4 枚） | 参考画像・説明の画像のアップロード。`images[]` を返す |
| `GET /api/images?q=&kind=&from=&to=&size=&favorite=&cursor=` ／ `GET /api/images/{id}` ／ `GET /api/images/{id}/file` ／ `GET /api/images/{id}/thumb` ／ `PATCH /api/images/{id}`（favorite）／ `DELETE /api/images/{id}` | ライブラリ |
| `GET /api/images/{id}/lineage` | 編集の系譜（親と子） |
| `GET /api/server/status` | `state`（ready/loading/stopped）・`model`・`quant`・`offload`・`started`・`queue_length`。5 秒ごとに画面が読む |
| `GET /api/admin/users` ／ `PATCH /api/admin/users/{id}`（role・disabled）／ `POST /api/admin/users/{id}/password-reset` | 利用者 |
| `GET /api/admin/allowlist` ／ `POST` ／ `DELETE /api/admin/allowlist/{login}` | 許可一覧 |
| `GET /api/admin/invites` ／ `POST` ／ `DELETE /api/admin/invites/{id}` | 招待リンク |
| `GET /api/admin/queue` ／ `POST /api/admin/jobs/{id}/cancel` | 全員の行列と取り消し |
| `GET /api/admin/usage` ／ `PUT /api/admin/settings` | 使用量と上限・`github_org`・メールの設定 |
| `GET /api/admin/server` | `/health`・`server.json` の中身・直近のログの末尾（`logs/serve-*.log` の最後の 50 行。コンテナでは `docker logs` を案内） |
| `GET /api/health` | Backend 自身の生存（compose の healthcheck） |

OpenAPI（`/api/openapi.json`）は開発時だけ出す（`DEBUG=1`）。

## 8. vLLM（既存のまま）と、コンテナのイメージ

- ホストで動かす（`start:dev` / `start:local`）ときは **`./setup.sh --background`**（#32）で起動し、Backend は `VLLM_URL` でつなぐ。`scripts/serve.sh` が書く `logs/server.json` を Backend が読む
- コンテナ（`start:container`）は `docker/Dockerfile.vllm` で作る。中身は `scripts/setup.sh` と同じ手順（cu130 / cu129 の選択は `--build-arg VARIANT=`）で `.venv` を作り、`plugin/`・`packages/qwen_image_core`・`scripts/` を入れ、`scripts/serve.sh` を `--host 0.0.0.0` で起動する（`serve.sh` に `HOST` 環境変数を足す。既定は `127.0.0.1` のまま）
  - GPU は `deploy.resources.reservations.devices`（NVIDIA Container Toolkit）。HF キャッシュは `~/.cache/huggingface/hub` を読み取り専用でマウントし、`HF_HUB_OFFLINE=1`。モデルの取得はコンテナの外で `./setup.sh --no-serve` を先に流す（README に書く）
  - 量子化・オフロード方式の選択は、コンテナの中で `scripts/autoconfig.py` が `nvidia-smi` と `/proc/meminfo` を見て行う。コンテナの RAM の上限（`mem_limit`）は autoconfig の見積もりに合わせて `compose.yaml` に書く（full-layer は約 30 GiB）
  - 公式の `vllm/vllm-openai` イメージを土台にする案は、vllm-omni 0.32.0 が vLLM 0.32.0 を要求し、plugin を editable で入れる必要があるため、**土台の版が合えば速い**。実装のときに `vllm/vllm-openai:v0.32.0` 系のタグがあるか確かめ、あればそれを `FROM` にして `requirements.txt` ＋ `plugin` を足す形にしてよい（判断は [app-implementation-plan.md](app-implementation-plan.md) の Phase 5）
- `compose.yaml` は 1 枚にし、ホストの違いは `autoconfig.py` と `.env` で吸収する。（スキル用の vLLM コンテナをホスト別の自己完結 compose にした 2026-07-28 の判断は、複数ホストへ配る道具の話で、ここは 1 リポジトリを各自の端末で動かす話なので対象が違う）

## 9. 起動の 3 通り

### 9.1 何がどこで動くか

| | `pnpm start:dev` | `pnpm start:local` | `pnpm start:container` |
|---|---|---|---|
| web | `next dev`（ホスト。3000） | `next build` → `next start`（ホスト。3000） | コンテナ（`Dockerfile.web`。3000） |
| api | `uvicorn --reload`（ホスト。8000） | `uvicorn`（ホスト。8000） | コンテナ（`Dockerfile.api`。8000） |
| db | コンテナ（`compose.yaml` の `db`。5432） | 同左 | コンテナ（同じ定義） |
| vllm | ホスト（`./setup.sh --background`。8091） | 同左 | コンテナ（`Dockerfile.vllm`。8091。GPU） |
| 画面の入口 | `http://<host>:3000` | 同左 | 同左 |
| build | しない | web を build | `docker compose up --build` |

- 起動スクリプト（`scripts/dev.mjs` ほか）は Node の標準モジュールだけで書き、1 つの端末に出力をまとめる（頭に `[web]` `[api]` を付ける）。**ポートが埋まっていたら中断**し、ほかの端末のサーバーを潰さない（WRMS と同じ）
- `start:dev` / `start:local` は、先に `db` を `docker compose up -d --wait db` で起こし、`alembic upgrade head` を流し、vLLM が `ready` でなければ**起こさずに案内だけ出す**（`./setup.sh --background` を打つのは利用者。GPU を使う処理は黙って始めない）。vLLM が無くても画面と DB は動く（ジョブは `server_stopped` で失敗する）
- `start:container` は `docker compose --profile all up --build`。`db` → `vllm`（healthcheck: `/health`。読み込みに数分かかるので `start_period: 600s`）→ `api` → `web` の順
- 止めるのは Ctrl-C。`db` は `stop` にとどめ、データは残す（消すときは `docker compose down -v`）

### 9.2 設定ファイル（`.config/`）

| ファイル | 用途 |
|---|---|
| `config.dev.json` | `start:dev` の既定（web 3000・api 8000・db 5432・vllm 8091。`host` は `0.0.0.0`。`origin` は `http://<LAN の IP>:3000` を起動時に検出して出す） |
| `config.local.json` | `start:local` の既定（同じ値） |
| `config.container.json` | `start:container` の既定（ホストへ公開するポートだけ） |
| `config.example.json` | 見本 |
| `config.*.local.json` | 手元だけの値（git 追跡外） |

秘密は `.env`（`.env.example` を用意する）。

### 9.3 本番（https）

- LAN の中で https にするときは、`compose.yaml` の `--profile https` で Caddy を前に置く（`https://<host>` → web）。証明書は社内 CA か自己署名を `docker/caddy/` に置く。**M2**（最初の版は http の IP 指定で動かす。#33 の決定）
- 本番用の OAuth App のコールバック URL は `https://<host>/api/auth/github/callback`

### 9.4 データの置き場所

| 場所 | 内容 | コンテナでの扱い |
|---|---|---|
| `data/`（`DATA_DIR`） | 画像の実体・縮小版・アップロード・印 | 名前付きボリューム `atelier-data` |
| PostgreSQL | 表 | 名前付きボリューム `atelier-db` |
| `~/.cache/huggingface/hub` | モデル | 読み取り専用のバインド |
| `logs/` | vLLM と起動スクリプトのログ | コンテナでは `docker logs` |
| `outputs/` | CLI の生成物と、外す前の Gradio の生成物（今までどおり） | 対象外（取り込みは M2） |

バックアップは `data/` と `pg_dump` の 2 つ（README に手順を書く）。

## 10. セキュリティ（LAN で複数人が使う前提）

- 認証なしで触れる口は `/login` 系・`/api/auth/*`・`/api/health` だけ。それ以外は 401
- 画像は所有者だけに返す。管理者も他人の画像とプロンプトは見ない（行列には種類と目安だけ）
- アップロードは拡張子ではなく中身（Pillow が開けるか）で判定し、サイズ・枚数の上限を付ける。保存名は UUID と SHA-256 で、利用者の文字列をパスに使わない
- パスワードは Argon2id、セッションの id は DB にハッシュで持つ、失敗の制限、本人確認のやり直し、`Origin` の照合（5.4 節）
- 秘密は `.env`。ログに Cookie・トークン・パスワードを出さない
- 非商用（Qwen Research License）は、初回登録の同意とフッターの 1 行で伝える（#33）

## 11. テスト

| 層 | 道具 | 内容 |
|---|---|---|
| api 単体・統合 | `pytest -n 8`、DB は compose の `db` を使う（テスト用の DB 名 `atelier_test`） | 認証の流れ（GitHub は `respx` でモック）、ジョブの受付と実行係（vLLM は**モックサーバー**。`image[]` の順番・送った JSON を記録する）、ライブラリの検索、権限 |
| qwen_image_core | `pytest` | 移す前の `scripts/` と同じ出力（画像の正規化・サイズ・プロンプト）を固定データで照合 |
| web 単体 | `vitest` | 部品・状態の保持（localStorage）・SSE の受け口 |
| web e2e | Playwright（Chrome） | 主要な流れ（ログイン → 生成 → ジョブ → ライブラリ → 編集 → 説明）。vLLM はモック、GitHub はモックの OAuth サーバー |
| 実機の確認 | 手動 | `./setup.sh --background` の vLLM で 1 回ずつ流す。**利用者の vLLM（8091）が動いているときは、テスト用の Backend を別のポートのモックに向け、実機のサーバーを引き継がない・止めない** |
| lint | `ruff` / `tsc --noEmit` / `eslint` | 必ず通す |

## 12. 決めたこと・決めていないこと

| 日付 | 項目 | 決定 |
|---|---|---|
| 2026-11-09 | 構成 | Next.js（apps/web）＋ FastAPI（apps/api）＋ PostgreSQL ＋ 既存 vLLM。issue の案のディレクトリ構成 |
| 2026-11-09 | 待ち行列 | DB の `jobs` を正本にした、Backend プロセス内の実行係 1 つ。Redis・Celery は使わない |
| 2026-11-09 | DB | dev / local でもコンテナの PostgreSQL。SQLite は使わない |
| 2026-11-09 | 共用コード | `scripts/` の純粋関数を `packages/qwen_image_core` へ移し、CLI と Backend で共用 |
| 2026-11-09 | 画面と API | 同一オリジン（Next.js の rewrites）。SSE で進み具合 |
| 2026-11-09 | Gradio | M1 がそろうまで残す。外すのは別 issue |
| 2026-11-10 | 説明文のストリーミング | plugin の `/v1/images/describe` に `stream` を足した（指定しなければ今までどおり）。ワーカーは別のプロセスなので、途中の文は一時ディレクトリのファイルで受け渡す。Backend は途中の文を SSE の `partial` で流し、DB には残さない |
| 2026-11-10 | 説明文の修正 | 完了した説明文だけ、`PATCH /api/jobs/{id}/text` で直せる。descriptions の行も書き換え、最初の文は `job.result.generated_text` に残す |
| 2026-11-10 | Gradio | #57 で外した（`scripts/webui.py`・`outputs_browser.py`・`server_info.py` と `gradio` の依存）。`outputs/` は取り込みの道具（M2）を作るまで残す |

| 決めていないこと | 決め方 |
|---|---|
| vLLM のイメージの土台（公式イメージ＋追加か、`setup.sh` と同じ手順か） | Phase 5 で公式イメージのタグと中の vLLM の版を確かめて決める |
| 使用量の上限の既定値 | 使ってみて決める（M2） |
| https の入口（Caddy）と証明書の配り方 | M2。最初の版は http |
| `outputs/history.jsonl` の取り込み | M2。取り込む道具を `scripts/` に置く |
