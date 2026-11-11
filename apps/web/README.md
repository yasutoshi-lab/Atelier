# apps/web（Frontend）

Next.js 16（App Router）・React 19・TypeScript・SWR。UI ライブラリは使わず、見た目の正本は `doc/design/mocks/`（配色・書体・部品の決まりは `mocks/README.md`）。設計は `doc/design/app-architecture.md` の 4 節。

```sh
pnpm --dir apps/web dev        # 単体で起こすとき（ふだんはルートの pnpm start:dev）
pnpm --dir apps/web lint
pnpm --dir apps/web typecheck  # next typegen && tsc
pnpm --dir apps/web test       # vitest（jsdom）。監視は test:watch
pnpm --dir apps/web build
pnpm --dir apps/web test:e2e   # e2e（認証 run.mjs・生成 run-generate.mjs・ライブラリ run-library.mjs・モバイルと axe run-polish.mjs）。ポートは E2E_*_PORT で変える
```

## 構成

```
src/
├── proxy.ts                 ログインの振り分け（旧 middleware）。Cookie atelier_session が無ければ /login?next= へ
├── app/
│   ├── layout.tsx           ルート。フォント・globals.css・utilities.css・SWRProvider
│   ├── (auth)/              ログイン不要の 1 段組み（layout.tsx がフッターの非商用の 1 行を出す）
│   │   ├── login/  signup/  invite/[code]/  password/forgot/  password/reset/[token]/
│   └── (app)/               アイコン列（PC）・タブバー（モバイル）・ヘッダー付き
│       ├── page.tsx  edit/  describe/  jobs/  library/  account/  settings/  admin/
├── components/
│   ├── ui/                  共通の部品（index.ts から import）
│   ├── shell/               (app) の枠: AppShell・Rail・TabBar・nav.ts（画面の一覧と画面名）・HeaderActions
│   ├── media/               編集・説明・ライブラリで共用（LibraryPicker・Sheet・翻訳・アップロード・ジョブ 1 件の追跡・useIsMobile）
│   └── header/              ヘッダーに差し込む部品（担当が分かれる。下の表）
├── lib/
│   ├── api.ts               ブラウザから Backend を呼ぶ（ApiError、401 でログインへ）
│   ├── server-api.ts        サーバー側（RSC など）から Backend を呼ぶ（API_ORIGIN 直結・Cookie を転送）
│   ├── swr.tsx              SWRConfig（fetcher = api）
│   ├── me.ts                useMe()（GET /api/me）
│   ├── errors.ts            error.kind → 日本語の文言
│   ├── routes.ts            Cookie 名・ログイン不要のパス・loginUrl / safeNext
│   └── types.ts             Backend の応答の型
├── styles/utilities.css     .mono .muted .cap .visually-hidden .img-placeholder .shimmer
└── font/                    同梱フォント（next/font/local と fonts.css）
```

### 置き場所の決まり

- **ページだけで使う部品は、そのページの下の `_components/` に置く**（例: `app/(app)/jobs/_components/JobTable.tsx`）。`_` で始まるフォルダはルートにならない。CSS も同じ場所に `*.module.css` で置く。
- 2 つ以上の画面で使う部品になったら `components/ui/` へ移す（移すときは両方の担当に知らせる）。
- `(app)` のページは `<h1>` を書かない。画面名はヘッダーが `components/shell/nav.ts` の `titleFor` で出す。画面を足すときは `nav.ts` に 1 行足す。ページの `metadata.title` は付けない（タブ名はどのページも `app/layout.tsx` の `Atelier-with-Qwen`）。
- ヘッダーの右側に画面ごとの部品（検索・「すべて既定に戻す」など）を出すときは、ページの中で `<HeaderActions>…</HeaderActions>`（`components/shell/HeaderActions`。Client Component の中で使う）。
- 色・大きさは `globals.css` の CSS 変数を使う。新しい色を足さない。
- アイコン（favicon・`apple-icon`・manifest の PNG・画面内の `LogoMark`）の形は `components/shell/logo-shape.ts` にまとめてある。形を変えたら `pnpm icons`（`scripts/build-icons.mjs`）で `app/icon.svg`・`app/favicon.ico`・`app/apple-icon.png`・`public/icon-*.png`・`doc/assets/icon.svg` を作り直す。PNG は手で描かない。

## 担当

| ファイル | 担当 |
|---|---|
| `app/(auth)/**`、`app/(app)/account/**`・`settings/**`・`admin/**` | Phase 2（認証） |
| `components/header/AccountMenu.tsx`・`SessionNotice.tsx`（期限切れ前の帯） | Phase 2 |
| `app/(app)/page.tsx`（生成）・`jobs/**` | Phase 3（生成・ジョブ） |
| `components/header/ServerStatus.tsx`・`QueueIndicator.tsx`（いまは固定表示の仮実装） | Phase 3 |
| `app/(app)/edit/**`・`describe/**`・`library/**` | Phase 4 |
| `components/ui/**`・`components/shell/**`・`lib/**`・`proxy.ts`・`styles/**` | 共有。変えるときは並行の担当に知らせる。`lib/errors.ts` への kind の追加・`lib/types.ts` への型の追加は各担当が足してよい |

## 共通の部品（`@/components/ui`）

| 部品 | 使いどころ（mocks） |
|---|---|
| `Button` / `ButtonLink` / `ButtonHint` | `variant`: `primary`（白地。1 画面に 1 つ）・`secondary`（既定。枠）・`ghost`・`danger`。`size`: `sm` 28px・`md` 32px・`lg` 44px。`block` で幅いっぱい。`type` の既定は `button` |
| `Field` ＋ `TextInput` / `TextArea` / `Select` | `Field` がラベル・右肩の `aside`・`hint`・`error` を出す。欄には同じ `id` と `invalid`、`aria-describedby={describedBy(id, { hint, error })}` を渡す。`TextInput size="lg"` はログイン系の画面の 42px |
| `Checkbox` / `Radio` | 同意・設定の項目／初回登録のメールアドレスの選択（枠付き） |
| `Segmented` | 枚数・描く／見る・テーマなど少数の選択（`aria-pressed`） |
| `Tabs` / `TabPanel` | 管理画面のタブ（←→ で移る） |
| `Chip` / `TagChip` | 絞り込み・よく使う指示（押せる）／許可一覧（× で外す） |
| `Badge` / `StatusDot` | 状態の点＋文字。`tone`: `accent` 実行中・`warn` 待ち・`ok` 完了・`err` 失敗・`muted` 取り消し。色だけで伝えない |
| `Notice` | 処理のエラー（`tone="err"` → `role="alert"`、自動で消さない）・注意・完了。`variant="banner"` は最上部の帯。1 ページに 1 つ |
| `Progress` | 10 秒を超える処理の 2px の線（`value` 0〜1） |
| `Spinner` | 2〜10 秒の待ち（途中で Progress に切り替えない） |
| `Panel` / `PanelTitle` | 線で囲んだまとまり（`surface` で面、`flush` で行の一覧） |
| `EmptyState`・`Avatar` | 一覧が空のとき・アカウントの丸 |

`Select`・`Spinner`・`EmptyState` は mocks に無いので、配色だけ合わせた最小の形にしてある。

## Backend の呼び方

```tsx
// 取得は SWR（キーは /api/... の URL。fetcher は SWRProvider が渡す）
const { data, error, isLoading } = useSWR<ServerStatus>("/api/server/status", { refreshInterval: 5000 });

// 送信は api()。失敗は ApiError（status・kind・fields）。画面の文言は describeError / errorMessage
try {
  await api("/api/jobs/generate", { method: "POST", body: formData });
} catch (e) {
  setNotice(describeError(e));          // <Notice tone="err">{notice}</Notice>
}
await api("/api/me", { method: "PATCH", json: { display_name } });
mutate(ME_KEY);                          // useMe() を取り直す
```

- 401 は `/login?next=<今のパス>` へ送る。`/api/auth/*`（ログインの失敗も 401）と `redirectOn401: false` は送らない。
- Backend の `error.message` は開発者向けなので画面に出さない。文言は `lib/errors.ts`（新しい kind はそこに足す）。
  画面で kind を見て独自の文を書かない。場面で文を変えるときは `ERROR_IN_CONTEXT` に「場面.kind」で足す。
  Backend に kind を足したら `lib/errors.test.ts` の `BACKEND_KINDS` にも足す（テストが apps/api を走査して漏れを見つける）
- モバイルの押せる大きさ（ui-requirements 6.3）: `Button` の md・lg と `Segmented` は 390 幅で 44 px。
  `e2e/mobile.spec.ts` が主な操作の 44 px と、ほかの押せる部分の 24 px を確かめ、`e2e/a11y.spec.ts` が axe で主要画面を調べる
- サーバー側（Server Component など）からは `serverApi` / `serverApiOrNull`（`lib/server-api.ts`）。

## Next.js 16 で気を付けること

`node_modules/next/dist/docs/` が正本（`AGENTS.md`）。

- `middleware.ts` は `proxy.ts` に改名され、関数名も `proxy`。実行は Node.js ランタイム固定（`runtime` は指定できない）。テストの道具は文書では `unstable_doesProxyMatch` だが、16.4.5 の実体は `unstable_doesMiddlewareMatch`。
- `params`・`searchParams`・`cookies()`・`headers()` は Promise（`await` が要る）。型は `PageProps<"/invite/[code]">`・`LayoutProps<"/">`（`next typegen` が作る。import 不要）。
- Client Component で `useSearchParams` を使うときは `<Suspense>` で包む（静的に描画できる範囲を保つ）。
- `next lint` は無い（`eslint` を直接使う）。`next dev`（出力は `.next/dev`）と `next build` は同時に動かせるが、**同じ `apps/web` で `next dev` を 2 つは起こせない**（ロックファイルで止まる）。同じ worktree で並行して画面を見るときは 1 つの dev サーバーを共用する。
