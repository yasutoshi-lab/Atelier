"use client";

import { useState } from "react";
import useSWR from "swr";
import { Avatar, ButtonLink, Notice, Spinner } from "@/components/ui";
import { ApiError } from "@/lib/api";
import { describeError } from "@/lib/errors";
import type { InviteInfo } from "@/lib/types";
import { formatDate } from "@/app/(app)/account/_lib/datetime";
import { AccessNote, AuthHead, authStyles as s, GitHubButton } from "../../../_components/AuthUi";
import { githubStartUrl, navigation } from "../../../_lib/auth";
import styles from "./InviteView.module.css";

export function InviteView({ code }: { code: string }) {
  const key = `/api/auth/invite/${encodeURIComponent(code)}`;
  const { data, error, isLoading } = useSWR<InviteInfo>(key, { revalidateOnFocus: false });
  const [leaving, setLeaving] = useState(false);

  const head = (
    <AuthHead
      eyebrow="招待"
      title="Atelier に招待されています"
      lead="画像の生成・編集・説明ができる、このサーバーの利用者になります"
      logo={false}
      align="left"
    />
  );

  if (isLoading) {
    return (
      <div className={`${s.column} ${s.wide}`}>
        {head}
        <div className={s.loading}>
          <Spinner label="招待を確かめています" showLabel />
        </div>
      </div>
    );
  }

  const invalid =
    error instanceof ApiError && (error.kind === "invite_invalid" || [400, 403, 404, 410].includes(error.status));
  if (error || !data) {
    return (
      <div className={`${s.column} ${s.wide}`}>
        {head}
        {invalid ? (
          <Notice tone="err" title="この招待リンクは使えません">
            期限が切れたか、使える回数の上限に達しています。招待した人に、新しいリンクを頼んでください。
          </Notice>
        ) : (
          <Notice tone="err">{describeError(error)}</Notice>
        )}
        <p className={s.note}>すでに登録している人は、ログインからどうぞ。</p>
        <ButtonLink href="/login" size="lg" block>
          ログインへ
        </ButtonLink>
        <AccessNote />
      </div>
    );
  }

  const inviter = data.invited_by;
  return (
    <div className={`${s.column} ${s.wide}`}>
      {head}
      <div className={s.card}>
        {inviter ? <Avatar name={inviter.display_name} src={inviter.avatar_url} size={40} /> : null}
        <div className={s.cardBody}>
          <span className={s.cardLabel}>招待した人</span>
          <span className={s.cardValue}>
            {inviter ? inviter.display_name : "管理者"}
            {inviter?.role === "admin" ? <span className="muted"> · 管理者</span> : null}
          </span>
        </div>
        <div className={`${s.cardEnd} ${s.cardBody}`}>
          <span className={s.cardLabel}>このリンク</span>
          <span className="mono">
            {formatDate(data.expires_at)} まで
            {` · 残り ${data.remaining} 回`}
          </span>
        </div>
      </div>

      <GitHubButton
        disabled={leaving}
        onClick={() => {
          setLeaving(true);
          navigation.assign(githubStartUrl({ invite: code, next: "/" }));
        }}
      />
      <p className={`${s.note} ${s.noteCenter}`}>
        GitHub のアカウントが要ります。持っていなければ{" "}
        <a className={s.inlineLink} href="https://github.com/signup" target="_blank" rel="noreferrer">
          github.com で作れます
        </a>
      </p>

      <section className={styles.flow} aria-labelledby="invite-flow">
        <h2 id="invite-flow" className={styles.flowTitle}>
          このあとの流れ
        </h2>
        <ol className={styles.steps}>
          <li>
            github.com で、このアプリに「ユーザー名と公開メールアドレスを読む」ことを許可します。リポジトリやコードには触れません。
          </li>
          <li>戻ってきたら、表示名を決めて、利用の条件（非商用・生成物の責任）に同意します。</li>
          <li>登録が終わると、そのまま生成の画面が開きます。</li>
        </ol>
      </section>
      <AccessNote />
    </div>
  );
}
