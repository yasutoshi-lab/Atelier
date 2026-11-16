"use client";

// 画像の説明（/describe）。見た目の正本は mocks/pc/03・mobile/06、機能は ui-requirements 5.4 節。
// - 画像は 1〜4 枚（ライブラリから・アップロード）。?image=<id> で来たらその 1 枚にする
// - 送信は POST /api/jobs/describe（image_ids[]・prompt・max_tokens・temperature）
// - 結果は job.result（text・truncated・usage）。説明文は Backend が画像に紐づけて残す
// - トークン単位のストリーミングは Backend に無い（M2）ので、経過時間と取り消しを出す

import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useId, useState, useSyncExternalStore } from "react";
import useSWR from "swr";
import { Button, ButtonHint, cx, Notice, Progress, Spinner, TextArea, TextInput } from "@/components/ui";
import { imageTitle } from "@/components/media/format";
import { useTrackedJob } from "@/components/media/jobs";
import { LibraryPicker } from "@/components/media/LibraryPicker";
import { RequestHistory } from "@/components/media/RequestHistory";
import { Sheet } from "@/components/media/Sheet";
import { isImageFile, uploadImages } from "@/components/media/upload";
import { api, ApiError } from "@/lib/api";
import { useNow } from "@/lib/clock";
import { describeError, errorMessage } from "@/lib/errors";
import { jobEvents, jobFromEvent } from "@/lib/events";
import { elapsedSeconds, formatAbout, formatClock, thumbUrl } from "@/lib/jobs";
import { useModel } from "@/lib/model";
import { loadForm, saveForm } from "@/lib/persist";
import type { Job, JobAccepted, LibraryImage } from "@/lib/types";
import {
  buildDescribeBody,
  DEFAULT_DESCRIBE_FORM,
  describeResult,
  loadDescribeForm,
  MAX_IMAGES,
  PRESETS,
  saveDescribeForm,
  validateDescribe,
  type DescribeErrors,
  type DescribeFormState,
} from "../_lib/describe";
import styles from "./describe.module.css";

/** 説明の目安（ui-requirements 1 節: 10〜90 秒）。進み具合の線はこの長さで伸ばす */
const DESCRIBE_SECONDS = 60;

function subscribeNothing() {
  return () => {};
}

export function DescribeScreen() {
  const mounted = useSyncExternalStore(subscribeNothing, () => true, () => false);
  if (!mounted) {
    return (
      <div className={styles.screen} aria-busy="true">
        <Spinner label="読み込み中" />
      </div>
    );
  }
  return <DescribeForm />;
}

function DescribeForm() {
  const { caps } = useModel();
  const router = useRouter();
  const search = useSearchParams();
  const imageParam = search.get("image");
  const promptId = useId();
  const tokensId = useId();
  const tempId = useId();
  const uploadId = useId();
  const imagesLabelId = useId();

  const [form, setForm] = useState<DescribeFormState>(() => {
    const saved = loadDescribeForm();
    return imageParam ? { ...saved, imageIds: [imageParam], currentJobId: null } : saved;
  });
  const [errors, setErrors] = useState<DescribeErrors>({});
  const [notice, setNotice] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [copied, setCopied] = useState(false);

  const patch = useCallback((p: Partial<DescribeFormState>) => setForm((f) => ({ ...f, ...p })), []);
  useEffect(() => saveDescribeForm(form), [form]);

  // ?image= を読んだら URL から外す
  useEffect(() => {
    if (imageParam) router.replace("/describe", { scroll: false });
  }, [imageParam, router]);

  const { job, startIn, queueEta, partial } = useTrackedJob(form.currentJobId, () => patch({ currentJobId: null }));
  const active = job?.status === "queued" || job?.status === "running";
  const result = job?.status === "done" ? describeResult(job) : null;

  // 完了した説明文を直す（書いている途中は直せない）。直している最中のジョブの id を持ち、
  // 別のジョブに移ったら自然に閉じる
  const [editingJobId, setEditingJobId] = useState<string | null>(null);
  const editing = job != null && editingJobId === job.id;
  const setEditing = (on: boolean) => setEditingJobId(on && job ? job.id : null);
  const [draft, setDraft] = useState("");
  const [saving, setSaving] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);
  const editId = useId();

  function startEdit(text: string) {
    setDraft(text);
    setEditError(null);
    setEditing(true);
  }

  async function saveText() {
    if (!job || saving) return;
    if (!draft.trim()) {
      setEditError("説明文を入れてください。");
      return;
    }
    setSaving(true);
    setEditError(null);
    try {
      const res = await api<Job | { job: Job }>(`/api/jobs/${encodeURIComponent(job.id)}/text`, {
        method: "PATCH",
        json: { text: draft },
      });
      const updated = jobFromEvent(res);
      if (updated) jobEvents().upsertJob(updated);
      setEditing(false);
    } catch (e) {
      setEditError(describeError(e));
    } finally {
      setSaving(false);
    }
  }

  function addIds(ids: string[]) {
    setForm((f) => {
      const next = [...f.imageIds];
      for (const id of ids) if (!next.includes(id) && next.length < MAX_IMAGES) next.push(id);
      return { ...f, imageIds: next };
    });
    setErrors((e) => ({ ...e, images: undefined }));
  }

  async function onUpload(files: FileList | null) {
    const list = Array.from(files ?? []).filter(isImageFile);
    if (!list.length) return;
    const room = MAX_IMAGES - form.imageIds.length;
    if (room <= 0) {
      setErrors((e) => ({ ...e, images: `画像は ${MAX_IMAGES} 枚までです。` }));
      return;
    }
    setUploading(true);
    setNotice(null);
    try {
      const imgs = await uploadImages(list.slice(0, room));
      addIds(imgs.map((i) => i.id));
      if (list.length > room) setErrors((e) => ({ ...e, images: `画像は ${MAX_IMAGES} 枚までです。` }));
    } catch (e) {
      setNotice(describeError(e));
    } finally {
      setUploading(false);
    }
  }

  async function submit() {
    if (submitting || active) return;
    const errs = validateDescribe(form);
    setErrors(errs);
    if (Object.keys(errs).length) {
      if (errs.maxTokens || errs.temperature) setSheetOpen(true);
      return;
    }
    setSubmitting(true);
    setNotice(null);
    try {
      const res = await api<JobAccepted>("/api/jobs/describe", { method: "POST", body: buildDescribeBody(form) });
      const accepted: Job = { ...res.job, queue: res.job.queue ?? res.queue ?? null };
      jobEvents().upsertJob(accepted);
      patch({ currentJobId: accepted.id });
      void jobEvents().refresh().catch(() => {});
    } catch (e) {
      if (e instanceof ApiError && e.fields.length) {
        const out: DescribeErrors = {};
        for (const f of e.fields) {
          const loc = String(f.loc[0] ?? "");
          if (loc === "max_tokens") out.maxTokens = errorMessage("invalid");
          if (loc === "temperature") out.temperature = errorMessage("invalid");
          if (loc.startsWith("image")) out.images = errorMessage("invalid");
        }
        setErrors(out);
      }
      setNotice(describeError(e));
    } finally {
      setSubmitting(false);
    }
  }

  /** 履歴から選んだリクエスト: 画像・指示・最大トークン数・temperature を戻し、その説明文を出す */
  function openRequest(picked: Job) {
    const p = picked.params;
    patch({
      imageIds: (picked.ref_image_ids ?? []).slice(0, MAX_IMAGES),
      prompt: String(p.prompt ?? DEFAULT_DESCRIBE_FORM.prompt),
      maxTokens: p.max_tokens != null ? String(p.max_tokens) : DEFAULT_DESCRIBE_FORM.maxTokens,
      temperature: p.temperature != null ? String(p.temperature) : DEFAULT_DESCRIBE_FORM.temperature,
      currentJobId: picked.id,
    });
    setErrors({});
    setNotice(null);
  }

  /** 「＋ 新規」: 画像・指示・条件を既定に戻し、結果を外す（前のリクエストは履歴に残る） */
  function newRequest() {
    patch({ ...DEFAULT_DESCRIBE_FORM, imageIds: [], currentJobId: null });
    setErrors({});
    setNotice(null);
  }

  async function cancel() {
    if (!job) return;
    setCancelling(true);
    try {
      const res = await api<Job | { job: Job } | undefined>(`/api/jobs/${encodeURIComponent(job.id)}/cancel`, { method: "POST" });
      jobEvents().upsertJob(jobFromEvent(res) ?? { ...job, cancel_requested: true });
    } catch (e) {
      setNotice(describeError(e));
    } finally {
      setCancelling(false);
    }
  }

  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setNotice("コピーできませんでした。文を選んでコピーしてください。");
    }
  }

  /** 生成画面のプロンプト欄に入れて、生成画面へ移る */
  function toGenerate(text: string) {
    saveForm({ ...loadForm(), prompt: text, promptJa: null, undoPrompt: null });
    router.push("/");
  }

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      void submit();
    }
  }

  const startText = queueEta == null ? "" : queueEta > 0 ? `開始まで ${formatAbout(queueEta)}` : "すぐに開始";
  const paramsSummary = `${form.maxTokens || "—"} tokens · temperature ${form.temperature || "—"}`;
  const params = (suffix: string) => (
    <div className={styles.params}>
      <div className={styles.field}>
        <label htmlFor={tokensId + suffix}>最大トークン数</label>
        <TextInput
          id={tokensId + suffix}
          inputMode="numeric"
          value={form.maxTokens}
          invalid={!!errors.maxTokens}
          onChange={(e) => patch({ maxTokens: e.currentTarget.value })}
        />
        {errors.maxTokens ? <p className={styles.errorText}>{errors.maxTokens}</p> : null}
      </div>
      <div className={styles.field}>
        <label htmlFor={tempId + suffix}>temperature</label>
        <TextInput
          id={tempId + suffix}
          inputMode="decimal"
          value={form.temperature}
          invalid={!!errors.temperature}
          onChange={(e) => patch({ temperature: e.currentTarget.value })}
        />
        {errors.temperature ? <p className={styles.errorText}>{errors.temperature}</p> : null}
      </div>
    </div>
  );

  return (
    <div className={styles.screen} onKeyDown={onKeyDown}>
      <form
        className={styles.panel}
        aria-label="説明の条件"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <div className={styles.panelBody}>
          <RequestHistory
            kind="describe"
            currentJobId={form.currentJobId}
            onSelect={openRequest}
            onNew={newRequest}
            onDeleted={(id) => {
              if (id === form.currentJobId) newRequest();
            }}
            disabled={submitting}
          />
          <div className={styles.card}>
            {/* 画像 */}
            <div className={styles.imagesBlock}>
              <div className={styles.labelRow}>
                <span id={imagesLabelId}>画像</span>
                <span className="muted mono">
                  {form.imageIds.length} / {MAX_IMAGES}
                </span>
              </div>
              <div className={styles.images} role="group" aria-labelledby={imagesLabelId}>
                {form.imageIds.map((id, i) => (
                  <div key={id} className={styles.imageItem}>
                    {/* eslint-disable-next-line @next/next/no-img-element -- 縮小版は Backend が作る */}
                    <img src={thumbUrl(id)} alt={`画像 ${i + 1}`} className={styles.imageThumb} />
                    <button
                      type="button"
                      className={styles.imageRemove}
                      aria-label={`画像 ${i + 1} を外す`}
                      onClick={() => patch({ imageIds: form.imageIds.filter((x) => x !== id) })}
                    >
                      <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden="true">
                        <path d="M6 6l12 12M18 6L6 18" />
                      </svg>
                    </button>
                  </div>
                ))}
                {form.imageIds.length < MAX_IMAGES ? (
                  <>
                    <label htmlFor={uploadId} className={cx(styles.imageAdd, uploading && styles.disabled)}>
                      {uploading ? (
                        <Spinner label="アップロード中" />
                      ) : (
                        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
                          <path d="M12 5v14M5 12h14" />
                        </svg>
                      )}
                      <span className="visually-hidden">画像をアップロード</span>
                    </label>
                    <input
                      id={uploadId}
                      type="file"
                      accept="image/*,.heic,.heif"
                      multiple
                      className="visually-hidden"
                      disabled={uploading}
                      onChange={(e) => {
                        void onUpload(e.currentTarget.files);
                        e.currentTarget.value = "";
                      }}
                    />
                  </>
                ) : null}
                {Array.from({ length: Math.max(0, MAX_IMAGES - form.imageIds.length - 1) }, (_, i) => (
                  <div key={`slot-${i}`} className={styles.imageSlot} aria-hidden="true" />
                ))}
              </div>
              <p className={styles.hint}>
                アップロードのほか、
                <button type="button" className={styles.linkButton} onClick={() => setPickerOpen(true)}>
                  ライブラリから選べます
                </button>
              </p>
              {errors.images ? <p className={styles.errorText}>{errors.images}</p> : null}
            </div>

            {/* よく使う指示 */}
            <div className={styles.presetsBlock}>
              <div className={cx(styles.labelRow, styles.pcOnly)}>
                <span>よく使う指示</span>
              </div>
              <div className={styles.presets} role="group" aria-label="よく使う指示">
                {PRESETS.map((p) => (
                  <button
                    key={p.label}
                    type="button"
                    className={styles.preset}
                    aria-pressed={form.prompt === p.prompt}
                    onClick={() => patch({ prompt: p.prompt })}
                  >
                    {p.label}
                  </button>
                ))}
              </div>
            </div>

            {/* 指示 */}
            <div className={styles.promptBlock}>
              <div className={cx(styles.labelRow, styles.pcOnly)}>
                <label htmlFor={promptId}>指示</label>
              </div>
              <TextArea
                id={promptId}
                aria-label="指示"
                rows={3}
                className={styles.prompt}
                value={form.prompt}
                onChange={(e) => patch({ prompt: e.currentTarget.value })}
              />
            </div>

            {/* 条件（PC は欄、モバイルは行からシート） */}
            <div className={styles.pcOnly}>{params("")}</div>
            <button type="button" className={styles.mobileRow} onClick={() => setSheetOpen(true)} aria-haspopup="dialog">
              <span className={styles.mobileRowLabel}>条件</span>
              <span className="mono">{paramsSummary}</span>
              <svg className={styles.chevron} width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                <path d="M9 6l6 6-6 6" />
              </svg>
            </button>
          </div>
        </div>

        <div className={styles.submitBar}>
          {/* 文章を作れないモデル（MiniMax-H3-Image）では送れない。過去の説明文は見られる（#92） */}
          {!caps.text_generation ? (
            <Notice tone="warn" className={styles.notice}>
              いま動いている {caps.name} では、説明文を作れません。前に作った説明文は、下の履歴とライブラリで見られます。
            </Notice>
          ) : null}
          {notice ? (
            <Notice tone="err" className={styles.notice}>
              {notice}
            </Notice>
          ) : null}
          <div className={styles.estimate}>
            <span>目安 10〜90 秒</span>
            <span>{startText}</span>
          </div>
          <Button type="submit" variant="primary" size="lg" block disabled={submitting || active} aria-busy={submitting || undefined}>
            {submitting ? "送信中" : result ? "もう一度 説明文を作る" : "説明文を作る"}
            <span className={styles.pcOnlyInline}>
              <ButtonHint>Ctrl ↵</ButtonHint>
            </span>
          </Button>
        </div>
      </form>

      <section className={styles.results} aria-label="説明文">
        {job ? (
          <>
            <StatusLine job={job} startIn={startIn} cancelling={cancelling} onCancel={cancel} result={result} />
            <div className={styles.output}>
              <div className={styles.outputHead}>
                <JobImages ids={job.ref_image_ids ?? []} />
              </div>
              {result && editing ? (
                <div className={styles.editBox}>
                  <label htmlFor={editId} className="cap">
                    説明文を直す
                  </label>
                  <TextArea
                    id={editId}
                    value={draft}
                    rows={8}
                    invalid={!!editError}
                    className={styles.editArea}
                    data-testid="describe-edit"
                    autoFocus
                    onChange={(e) => setDraft(e.currentTarget.value)}
                  />
                  {editError ? <p className={styles.errorText}>{editError}</p> : null}
                  <div className={styles.outputActions}>
                    <Button size="sm" variant="primary" disabled={saving} aria-busy={saving || undefined} onClick={() => void saveText()}>
                      {saving ? "保存中" : "保存"}
                    </Button>
                    <Button size="sm" variant="ghost" disabled={saving} onClick={() => setEditing(false)}>
                      やめる
                    </Button>
                    <span className={styles.outputNote}>画像に紐づけた説明文も書き換わります</span>
                  </div>
                </div>
              ) : result ? (
                <>
                  <p className={styles.text} data-testid="describe-text">
                    {result.text}
                  </p>
                  <div className={styles.outputActions}>
                    <Button size="sm" onClick={() => void copy(result.text)}>
                      {copied ? "コピーしました" : "コピー"}
                    </Button>
                    <Button size="sm" onClick={() => toGenerate(result.text)}>
                      生成のプロンプトに入れる
                    </Button>
                    <Button size="sm" onClick={() => startEdit(result.text)}>
                      直す
                    </Button>
                    <span className={styles.outputNote}>{result.edited ? "直した文です。" : ""}画像に紐づけて残ります</span>
                  </div>
                  {result.truncated ? (
                    <p className={styles.warnText} data-testid="describe-truncated">
                      上限の {result.maxTokens ?? form.maxTokens} トークンに達しました。文が途中で切れている可能性があります。
                    </p>
                  ) : null}
                </>
              ) : job.status === "failed" ? (
                <Notice tone="err" title="説明文を作れませんでした" action={<Button size="sm" onClick={() => void submit()}>やり直す</Button>}>
                  {errorMessage(job.error?.kind ?? "unknown")}
                </Notice>
              ) : job.status === "cancelled" ? (
                <p className="muted">取り消しました。</p>
              ) : partial ? (
                <p className={cx(styles.text, styles.streaming)} data-testid="describe-partial">
                  {partial}
                  <span className={styles.caret} aria-hidden="true" />
                </p>
              ) : (
                <p className={cx("muted", styles.writing)}>書いた分から、ここに説明文が出ます。</p>
              )}
            </div>
          </>
        ) : (
          <div className={styles.empty}>
            <p className={styles.emptyTitle}>ここに説明文が出ます</p>
            <p className="muted">画像を選んで「説明文を作る」を押してください。Ctrl（⌘）＋ Enter でも送れます。</p>
          </div>
        )}
      </section>

      <LibraryPicker
        open={pickerOpen}
        onClose={() => setPickerOpen(false)}
        title="説明する画像を選ぶ"
        max={Math.max(1, MAX_IMAGES - form.imageIds.length)}
        onPick={(imgs) => {
          setPickerOpen(false);
          addIds(imgs.map((i) => i.id));
        }}
      />
      <Sheet open={sheetOpen} onClose={() => setSheetOpen(false)} title="条件">
        {params("-sheet")}
      </Sheet>
    </div>
  );
}

function StatusLine({
  job,
  startIn,
  cancelling,
  onCancel,
  result,
}: {
  job: Job;
  startIn: number | null;
  cancelling: boolean;
  onCancel: () => void;
  result: ReturnType<typeof describeResult>;
}) {
  const now = useNow(job.status === "running");
  if (job.status === "queued" || job.status === "running") {
    const elapsed = now ? elapsedSeconds(job.started_at, now) : null;
    const requested = job.cancel_requested || cancelling;
    return (
      <div role="status" className={styles.status}>
        <div className={styles.statusLine}>
          <span className="cap">{job.status === "queued" ? "待ち" : "書いています"}</span>
          <span className="muted mono" data-testid="describe-progress">
            {job.status === "queued"
              ? `${job.queue?.position ? `${job.queue.position} 番目` : "次に始まります"}${startIn ? ` · 開始まで ${formatAbout(startIn)}` : ""}`
              : `${elapsed != null ? formatClock(elapsed) : "0:00"} 経過`}
          </span>
          <Button size="sm" className={styles.pushRight} disabled={requested} onClick={onCancel}>
            {requested ? "取り消し中" : "取り消し"}
          </Button>
        </div>
        <Progress
          value={job.status === "running" && elapsed != null ? Math.min(0.95, elapsed / DESCRIBE_SECONDS) : 0}
          label="説明文の進み具合"
          valueText={job.status === "queued" ? "待ち" : "書いています"}
        />
      </div>
    );
  }
  if (job.status === "done") {
    return (
      <div role="status" className={styles.statusLine}>
        <span className={styles.dotOk} aria-hidden="true" />
        <span>完了</span>
        <span className="muted mono">
          {job.seconds != null ? formatClock(job.seconds) : ""}
          {result?.completion != null ? ` · ${result.completion} / ${result.maxTokens ?? "—"} tokens` : ""}
        </span>
      </div>
    );
  }
  return null;
}

/** 説明した画像（1 枚目の名前を添える） */
function JobImages({ ids }: { ids: string[] }) {
  const first = ids[0];
  const { data } = useSWR<LibraryImage>(first ? `/api/images/${encodeURIComponent(first)}` : null, { revalidateOnFocus: false });
  return (
    <>
      <div className={styles.outputThumbs}>
        {ids.map((id, i) => (
          // eslint-disable-next-line @next/next/no-img-element -- 縮小版は Backend が作る
          <img key={id} src={thumbUrl(id)} alt={`説明した画像 ${i + 1}`} className={styles.outputThumb} />
        ))}
      </div>
      <span className={cx("muted", styles.outputTitle)}>
        {data ? `${imageTitle(data)} の画像` : ""}
        {ids.length > 1 ? `ほか ${ids.length - 1} 枚` : ""}
      </span>
    </>
  );
}
