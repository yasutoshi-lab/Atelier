# GitHub でのログイン

既定のログインは、メールアドレスとパスワードです（[README](../README.md#クイックスタート)）。
このページでは、GitHub のアカウントでもログインできるようにする手順を書きます。両方を併用できます。

| | メールアドレスとパスワード（既定） | GitHub |
|---|---|---|
| 用意するもの | なし | GitHub の OAuth App と、`.env` の 3 項目 |
| 最初の管理者 | `pnpm user:create --role admin` で作る | `ADMIN_GITHUB_LOGIN` に書いた人が、初回のログインで管理者になる |
| ほかの人を入れる | 管理者が `pnpm user:create` で作る | 管理者が画面で許可一覧に足すか、招待リンクを渡す。Organization の指定もできる |
| 本人が登録する | できない | できる（許可された人が初回にログインすると、登録の画面に進む） |

## 1. OAuth App を作る

GitHub の Settings → Developer settings → OAuth Apps → New OAuth App で作ります。Organization の持ち物にするなら、その Organization の Settings から作ります。

| 欄 | 開発用（dev・local） | 本番用 |
|---|---|---|
| Application name | `Atelier (dev)` など | `Atelier` など |
| Homepage URL | `http://localhost:3000` | `https://<ホスト名>` |
| Authorization callback URL | `http://localhost:3000/api/auth/github/callback` | `https://<ホスト名>/api/auth/github/callback` |

- 作ったら「Generate a new client secret」を押し、Client ID と Client Secret を控えます。Secret は作った直後にしか表示されません
- **開発用と本番用は別の App にします。** コールバック URL は App ごとに 1 つで、開く URL が変わると GitHub がログイン後に戻せなくなるためです
- コールバック URL の末尾は `/api/auth/github/callback` です（Next.js が Backend へ中継します）
- https の入口（Caddy）はまだありません（M2）。本番用の App は、https にしてから使います

## 2. `.env` に書く

| 変数 | 必須 | 書くこと |
|---|---|---|
| `GITHUB_CLIENT_ID` / `GITHUB_CLIENT_SECRET` | ○ | 手順 1 で控えた値 |
| `ADMIN_GITHUB_LOGIN` | 最初だけ ○ | 自分の GitHub のユーザー名。この人が初回のログインで管理者になる。管理者がすでにいれば要らない |
| `GITHUB_REDIRECT_URL` | | OAuth App のコールバック URL と同じ値。既定は `<ALLOWED_ORIGINS の先頭>/api/auth/github/callback`（ふつうは `http://localhost:3000/...`）。LAN の IP で開くときに書く（下記） |
| `GITHUB_ORG` | | この Organization のメンバーなら入れるようにする。スコープに `read:org` が加わる |

書いたら `pnpm start:local` を起動し直します。ログイン画面の「GitHub で続ける」から入れます。
`GITHUB_CLIENT_ID`・`GITHUB_CLIENT_SECRET` が無いままでもボタンは出ますが、押すと「GitHub でのログインが設定されていません」と出ます。

## 3. ログインできる人を決める

`ADMIN_GITHUB_LOGIN` の人のほかは、管理者が画面の「管理」→「ログインできる人」で入れます。
許可一覧が空で、招待も Organization も無いうちは、GitHub では `ADMIN_GITHUB_LOGIN` の人だけがログインできます。

| 方法 | 内容 |
|---|---|
| 許可一覧 | GitHub のユーザー名を 1 人ずつ足す |
| 招待リンク | 期限と回数を付けたリンクを作って渡す。開いた人が GitHub でログインすると登録され、許可一覧にも入る |
| Organization | `GITHUB_ORG`（または画面の設定）のメンバーなら入れる。Organization の設定（Third-party access）で、この OAuth App を許可してもらう |

初めての人は、ログインのあと初回登録の画面に進みます。表示名とメールアドレスを確かめ、非商用のライセンスと生成物の責任に同意すると登録が終わります。

## 4. メールアドレスとパスワードと併用する

- GitHub で登録した人も、「アカウント」でメールアドレスとパスワードを設定すれば、メールアドレスとパスワードで入れます
- `pnpm user:create` で作った人も、「アカウント」で GitHub を連携できます。連携すると、その人の GitHub のユーザー名が許可一覧に自動で入り（メモは「GitHub の連携で追加」）、連携のあとは GitHub でもパスワードでもログインできます。
  その人を入れないようにするときは、「管理」→「利用者」で無効にします。許可一覧から外すだけでは、GitHub を連携した人はパスワードでも入れなくなります
- GitHub の連携を外せるのは、パスワードを設定している人だけです

## ほかの PC やスマートフォンから開くとき

`http://<この PC の IP>:3000` で開くときは、GitHub がログイン後に戻す URL を、開く URL にそろえます。

1. OAuth App の Authorization callback URL を `http://<この PC の IP>:3000/api/auth/github/callback` に変える
2. `.env` に同じ値を `GITHUB_REDIRECT_URL=` として書き足し、`pnpm start:local` を起動し直す

ログインを始めた URL と戻ってくる URL のオリジンが違うと、「ログインをやり直してください」になります。この PC からも、同じ IP の URL で開いてください。
IP が DHCP で変わるとずれるので、ルーターで IP を固定するか、ホスト名を使います（[LAN の別の端末から開く](setup.md#lan-の別の端末から開く)）。

## うまく動かないとき

- **GitHub の画面で `The redirect_uri is not associated with this application`** → OAuth App のコールバック URL と `GITHUB_REDIRECT_URL`（既定は `http://localhost:<port>/api/auth/github/callback`）が違う。どちらかに合わせる
- **「ログインをやり直してください」が続く** → ログインを始めた URL（`localhost` など）と、戻ってきた URL（`GITHUB_REDIRECT_URL`）のオリジンが違う。開く URL を 1 つに決める
- **「この GitHub アカウント（…）は登録されていません」** → 許可一覧に無い。管理者が「ログインできる人」に足す。最初の 1 人なら `ADMIN_GITHUB_LOGIN` の綴りを確かめる
- **「GitHub でのログインが設定されていません」** → `.env` の `GITHUB_CLIENT_ID`・`GITHUB_CLIENT_SECRET` が空。書いてから起動し直す

ログインの流れと、戻り先の一覧は `apps/api/app/router/auth.py` の docstring にあります。
