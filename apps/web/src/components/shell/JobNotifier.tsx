"use client";

// 画面の外で終わったジョブの知らせ（ui-requirements 5.2 節「通知」・6.2 節）。判定は lib/job-notices.ts。
// 完了は数秒で消える小さな表示（role="status"）、失敗は閉じるまで残る表示（role="alert"）。
// 設定の「画面内で知らせる」（notify.in_app）を切っていれば出さない（バッジも数えない）。

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";
import useSWR from "swr";
import { Button } from "@/components/ui";
import { errorMessage } from "@/lib/errors";
import { useJobEvents } from "@/lib/events";
import { finishedOutside, jobNotices, useJobNotices, type JobNotice } from "@/lib/job-notices";
import { jobTitle } from "@/lib/jobs";
import type { Job } from "@/lib/types";
import { parseSettings, SETTINGS_KEY } from "@/app/(app)/settings/_lib/settings";
import styles from "./AppShell.module.css";

const DONE_VISIBLE_MS = 5000;

function resultHref(job: Job): string {
  if (job.kind === "describe") return `/describe?job=${encodeURIComponent(job.id)}`;
  if (job.kind === "edit") return `/edit?job=${encodeURIComponent(job.id)}`;
  return `/?job=${encodeURIComponent(job.id)}`;
}

function DoneNotice({ notice }: { notice: JobNotice }) {
  useEffect(() => {
    const t = setTimeout(() => jobNotices.dismiss(notice.id), DONE_VISIBLE_MS);
    return () => clearTimeout(t);
  }, [notice.id]);
  return (
    <div className={styles.toast}>
      <span>{jobTitle(notice.job)} が終わりました。</span>
      <Link href={resultHref(notice.job)} className={styles.toastLink} onClick={() => jobNotices.dismiss(notice.id)}>
        結果を見る
      </Link>
    </div>
  );
}

function FailedNotice({ notice }: { notice: JobNotice }) {
  return (
    <div className={`${styles.toast} ${styles.toastErr}`}>
      <span>
        {jobTitle(notice.job)} が失敗しました。{errorMessage(notice.job.error?.kind ?? "unknown")}
      </span>
      <Link href="/jobs" className={styles.toastLink} onClick={() => jobNotices.dismiss(notice.id)}>
        ジョブを見る
      </Link>
      <Button size="sm" variant="ghost" onClick={() => jobNotices.dismiss(notice.id)} aria-label="この知らせを閉じる">
        閉じる
      </Button>
    </div>
  );
}

export function JobNotifier() {
  const pathname = usePathname();
  const { jobs } = useJobEvents();
  const { notices } = useJobNotices();
  const { data } = useSWR<{ settings: unknown }>(SETTINGS_KEY, { revalidateOnFocus: false });
  const inApp = parseSettings(data?.settings ?? {}).notify.in_app;
  const prev = useRef(jobs);

  useEffect(() => {
    const finished = finishedOutside(prev.current, jobs, pathname);
    prev.current = jobs;
    if (inApp) jobNotices.push(finished);
  }, [jobs, pathname, inApp]);

  useEffect(() => {
    if (pathname === "/jobs") jobNotices.seen();
  }, [pathname]);

  const done = notices.filter((n) => n.job.status === "done");
  const failed = notices.filter((n) => n.job.status !== "done");
  return (
    <div className={styles.toasts}>
      {/* 読み上げの領域は常に置いておく（中身が増えたときに読まれるように） */}
      <div role="status">
        {done.map((n) => (
          <DoneNotice key={n.id} notice={n} />
        ))}
      </div>
      <div role="alert">
        {failed.map((n) => (
          <FailedNotice key={n.id} notice={n} />
        ))}
      </div>
    </div>
  );
}

/** ジョブのタブに付けるバッジ（画面の外で終わった件数）。0 なら何も出さない */
export function JobsBadge() {
  const { unseen } = useJobNotices();
  if (!unseen) return null;
  return (
    <span className={styles.badge}>
      {unseen > 9 ? "9+" : unseen}
      <span className="visually-hidden"> 件の新しい結果</span>
    </span>
  );
}
