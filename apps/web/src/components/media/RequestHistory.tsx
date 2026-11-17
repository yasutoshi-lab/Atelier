"use client";

// 生成・編集・説明の画面の「＋ 新規」と「履歴」（入力欄の上）。
// - 「＋ 新規」: 入力を空にして新しいリクエストを始める（前のリクエストは履歴に残る）
// - 「履歴」: その画面の種類のジョブを新しい順に出す（PC は右から、モバイルは下から）。選ぶと、
//   画面がそのリクエストの条件を欄に戻し、結果を出す。直して送ると新しいリクエストになる
// - 各行の「削除」（#70）: リクエストと、その中で作った画像（ファイルも）・説明文を消す。待ち・実行中は消せない

import { useId, useState } from "react";
import useSWRInfinite from "swr/infinite";
import { Badge, Button, cx, Notice, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { describeError } from "@/lib/errors";
import { useRevalidateOnJobChanges } from "@/lib/events";
import { STATUS_LABEL, STATUS_TONE, thumbUrl } from "@/lib/jobs";
import type { Job, JobDeleted, JobList } from "@/lib/types";
import { ConfirmDelete, requestDeleteText } from "./ConfirmDelete";
import { historyMeta, historyText, historyThumbId, historyUrl, type HistoryKind } from "./history";
import styles from "./media.module.css";
import { Sheet } from "./Sheet";

export type RequestHistoryProps = {
  kind: HistoryKind;
  /** いま欄に出しているリクエスト（一覧で印を付ける） */
  currentJobId: string | null;
  onSelect: (job: Job) => void;
  onNew: () => void;
  /** リクエストを消した（いま出しているものなら、画面は「新規」に戻す） */
  onDeleted?: (jobId: string) => void;
  disabled?: boolean;
};

export function RequestHistory({ kind, currentJobId, onSelect, onNew, onDeleted, disabled }: RequestHistoryProps) {
  const [open, setOpen] = useState(false);
  return (
    <div className={styles.historyBar}>
      <Button size="sm" onClick={onNew} disabled={disabled} data-testid="request-new">
        ＋ 新規
      </Button>
      <Button size="sm" variant="ghost" onClick={() => setOpen(true)} aria-haspopup="dialog" data-testid="request-history">
        履歴
      </Button>
      <Sheet open={open} onClose={() => setOpen(false)} title="履歴" confirm={false} side>
        {open ? (
          <HistoryList
            kind={kind}
            currentJobId={currentJobId}
            onSelect={(job) => {
              setOpen(false);
              onSelect(job);
            }}
            onDeleted={onDeleted}
          />
        ) : null}
      </Sheet>
    </div>
  );
}

function HistoryList({
  kind,
  currentJobId,
  onSelect,
  onDeleted,
}: {
  kind: HistoryKind;
  currentJobId: string | null;
  onSelect: (job: Job) => void;
  onDeleted?: (jobId: string) => void;
}) {
  const labelId = useId();
  const [removing, setRemoving] = useState<Job | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const { data, error, size, setSize, isLoading, isValidating, mutate } = useSWRInfinite<JobList>(
    (i, prev: JobList | null) => (i === 0 ? historyUrl(kind) : prev?.next_cursor ? historyUrl(kind, prev.next_cursor) : null),
    { revalidateFirstPage: true, revalidateOnFocus: false },
  );
  // ジョブが終わったとき・画面に戻ったときに読み直す（開いたときは revalidateFirstPage で読む。#145）
  useRevalidateOnJobChanges(mutate, false);
  const jobs = (data ?? []).flatMap((p) => p.items ?? []);
  const hasMore = !!data?.[data.length - 1]?.next_cursor;
  if (isLoading) return <Spinner label="読み込み中" />;
  if (error && !data) return <Notice tone="err">{describeError(error)}</Notice>;
  if (!jobs.length) return <p className="muted">まだリクエストがありません。</p>;

  async function remove(job: Job) {
    setBusy(true);
    setNotice(null);
    try {
      await api<JobDeleted>(`/api/jobs/${encodeURIComponent(job.id)}`, { method: "DELETE" });
      await mutate();
      onDeleted?.(job.id);
    } catch (e) {
      setNotice(describeError(e));
    } finally {
      setBusy(false);
      setRemoving(null);
    }
  }

  return (
    <>
      {notice ? <Notice tone="err">{notice}</Notice> : null}
      <p id={labelId} className={cx("muted", styles.historyNote)}>
        選ぶと、そのときの条件を欄に戻して結果を出します。直して送ると新しいリクエストになります。
      </p>
      <ul className={styles.historyList} aria-labelledby={labelId}>
        {jobs.map((job) => {
          const thumb = historyThumbId(job);
          const current = job.id === currentJobId;
          const active = job.status === "queued" || job.status === "running";
          return (
            <li key={job.id} className={styles.historyRow}>
              <button
                type="button"
                className={styles.historyItem}
                aria-current={current ? "true" : undefined}
                data-testid="history-item"
                data-job-id={job.id}
                onClick={() => onSelect(job)}
              >
                {thumb ? (
                  // eslint-disable-next-line @next/next/no-img-element -- 縮小版は Backend が作る
                  <img src={thumbUrl(thumb)} alt="" className={styles.historyThumb} />
                ) : (
                  <span className={cx(styles.historyThumb, "img-placeholder")} aria-hidden="true" />
                )}
                <span className={styles.historyBody}>
                  <span className={styles.historyText}>{historyText(job) || "（文なし）"}</span>
                  <span className={cx("muted mono", styles.historyMeta)}>
                    {historyMeta(job)}
                    {current ? " · 表示中" : ""}
                  </span>
                </span>
                {job.status !== "done" ? <Badge tone={STATUS_TONE[job.status]}>{STATUS_LABEL[job.status]}</Badge> : null}
              </button>
              <button
                type="button"
                className={styles.historyDelete}
                aria-label={`「${historyText(job) || "文なし"}」のリクエストを削除`}
                title={active ? "待ち・実行中は消せません" : "削除"}
                disabled={active || busy}
                data-testid="history-delete"
                onClick={() => setRemoving(job)}
              >
                <TrashIcon />
              </button>
            </li>
          );
        })}
      </ul>
      {hasMore ? (
        <Button size="sm" disabled={isValidating} onClick={() => void setSize(size + 1)}>
          {isValidating ? "読み込み中" : "さらに読み込む"}
        </Button>
      ) : null}
      <ConfirmDelete
        open={!!removing}
        title="このリクエストを削除しますか"
        busy={busy}
        onCancel={() => setRemoving(null)}
        onConfirm={() => removing && void remove(removing)}
      >
        <p>
          {removing
            ? requestDeleteText(
                removing.images?.filter((i) => i.kind !== "mark").length ?? 0,
                removing.images?.filter((i) => i.favorite).length ?? 0,
              )
            : null}
        </p>
      </ConfirmDelete>
    </>
  );
}

export function TrashIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
      <path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3" />
    </svg>
  );
}
