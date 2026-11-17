"use client";

// 生成（/）。見た目の正本は mocks/pc/01・mobile/01・02、機能は ui-requirements 5.1 節。
// - 入力（プロンプト・条件・参考画像の並び・いまのジョブ）は localStorage、参考画像の実体は IndexedDB
// - 送信は POST /api/jobs/generate（multipart。参考画像は ref_images[] で一緒に送る）
// - 進み具合は lib/events.ts（SSE。切れたら 5 秒ごとのポーリング）
// - ?job=<id> でそのジョブの結果を出し、?from=<id> でそのジョブの条件を欄に読み込む（ジョブ画面から来る）

import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useId, useMemo, useRef, useState, useSyncExternalStore } from "react";
import useSWR from "swr";
import { RequestHistory } from "@/components/media/RequestHistory";
import { Button, ButtonHint, cx, Notice, Spinner, TextArea } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { describeError, errorMessage, needsNewConditions } from "@/lib/errors";
import { jobEvents, jobFromEvent, useJobEvents, waitForJob } from "@/lib/events";
import { DEFAULT_SECONDS_PER_IMAGE, fileUrl, formatAbout, jobStartIn, modelDefaults } from "@/lib/jobs";
import {
  addRecent,
  loadForm,
  loadRecent,
  saveForm,
  type GenerateFormState,
  type RecentImage,
} from "@/lib/persist";
import { useModel } from "@/lib/model";
import type { Job, JobAccepted, TranslateTarget } from "@/lib/types";
import {
  buildGenerateBody,
  MAX_REF_IMAGES,
  refLimitHint,
  customSize,
  effectiveCount,
  fieldsFromParams,
  resolveSize,
  validateForm,
  type FormErrors,
} from "./form";
import styles from "./generate.module.css";
import { ImageViewer, type ViewerImage } from "./ImageViewer";
import { Options, optionsSummary } from "./Options";
import { OptionsSheet } from "./OptionsSheet";
import { RefImages } from "./RefImages";
import { ResultPane } from "./ResultPane";
import { useRefImages } from "./useRefImages";
import { generateDefaults, isFirstGenerate } from "../settings/_lib/settings";


function subscribeNothing() {
  return () => {};
}

/** 入力は localStorage から戻すので、ブラウザで描くまで中身を出さない（水和のずれを避ける）。 */
export function GenerateScreen() {
  const mounted = useSyncExternalStore(subscribeNothing, () => true, () => false);
  if (!mounted) {
    return (
      <div className={styles.screen} aria-busy="true">
        <Spinner label="読み込み中" />
      </div>
    );
  }
  return <GenerateForm />;
}

/** 422 の欄の位置 → 画面の欄 */
const FIELD_BY_LOC: Record<string, keyof FormErrors> = {
  prompt: "prompt",
  seed: "seed",
  steps: "steps",
  cfg_scale: "cfg",
  ref_images: "refs",
  "ref_images[]": "refs",
  size: "width",
  n: "count",
};

function fieldErrors(err: ApiError): FormErrors {
  const out: FormErrors = {};
  for (const f of err.fields) {
    const key = FIELD_BY_LOC[String(f.loc[0] ?? "")];
    if (key) out[key] = errorMessage("invalid");
  }
  return out;
}

function imagesToRecent(job: Job): RecentImage[] {
  return (job.images ?? [])
    .slice()
    .reverse()
    .map((img) => ({
      id: img.id,
      jobId: job.id,
      seed: img.seed ?? null,
      width: img.width ?? null,
      height: img.height ?? null,
      prompt: String(job.params.prompt ?? ""),
    }));
}

function GenerateForm() {
  const router = useRouter();
  const search = useSearchParams();
  const promptId = useId();
  const refsLabelId = useId();
  const promptRef = useRef<HTMLTextAreaElement>(null);

  const [form, setForm] = useState<GenerateFormState>(() => {
    // 初めて開いたときは、設定の「生成の既定値」（縦横比・枚数）から始める
    const saved = isFirstGenerate() ? { ...loadForm(), ...generateDefaults() } : loadForm();
    const jobParam = search.get("job");
    return jobParam ? { ...saved, currentJobId: jobParam } : saved;
  });
  const [recent, setRecent] = useState<RecentImage[]>(() => loadRecent().filter((r) => r.jobId !== form.currentJobId));
  const [errors, setErrors] = useState<FormErrors>({});
  const [notice, setNotice] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [translating, setTranslating] = useState<TranslateTarget | null>(null);
  const [cancelling, setCancelling] = useState(false);
  const [sheetOpen, setSheetOpen] = useState(false);
  // 拡大表示: 前後へ移る範囲の一覧と、開いている位置
  const [viewing, setViewing] = useState<{ list: Array<ViewerImage & { jobId?: string }>; index: number } | null>(null);
  const viewer = viewing ? (viewing.list[viewing.index] ?? null) : null;
  const translateAbort = useRef<AbortController | null>(null);

  const patch = useCallback((p: Partial<GenerateFormState>) => setForm((f) => ({ ...f, ...p })), []);

  // 入力を保存する（打つたびに。localStorage は同期で速い）
  useEffect(() => saveForm(form), [form]);

  const onIdsChange = useCallback((refIds: string[]) => patch({ refIds }), [patch]);
  const refs = useRefImages(form.refIds, onIdsChange);

  const { status: server, caps } = useModel();
  const defaults = modelDefaults(server);
  const perImage = DEFAULT_SECONDS_PER_IMAGE;

  // いまのジョブ（SSE の値を優先。無ければ 1 回読む）
  const events = useJobEvents();
  const liveJob = form.currentJobId ? events.jobs[form.currentJobId] : undefined;
  const { data: fetched } = useSWR<Job | { job: Job }>(
    form.currentJobId && !liveJob ? `/api/jobs/${encodeURIComponent(form.currentJobId)}` : null,
    {
      revalidateOnFocus: false,
      onError: (err) => {
        if (err instanceof ApiError && err.status === 404) patch({ currentJobId: null });
      },
    },
  );
  const currentJob: Job | null = useMemo(() => {
    const base = liveJob ?? jobFromEvent(fetched) ?? null;
    if (!base) return null;
    // 位置は行列の値が新しい（ほかのジョブが終わるたびに queue が届く）
    const item = events.queue?.items.find((i) => i.job_id === base.id);
    return item && base.status === "queued" && base.queue?.position !== item.position
      ? { ...base, queue: { position: item.position, eta_seconds: base.queue?.eta_seconds ?? item.eta_seconds } }
      : base;
  }, [liveJob, fetched, events.queue]);

  // 終わったジョブの画像を「この画面の結果」に残す（画面の state には、次のジョブに移るときに入れる）
  useEffect(() => {
    if (currentJob?.status === "done" && currentJob.images?.length) addRecent(imagesToRecent(currentJob));
  }, [currentJob]);

  /** いまのジョブの画像を「この画面の結果」へ送ってから、次のジョブに切り替える */
  const switchJob = useCallback(
    (jobId: string | null) => {
      if (currentJob?.images?.length) {
        const prev = imagesToRecent(currentJob);
        setRecent((r) => [...prev, ...r.filter((x) => !prev.some((p) => p.id === x.id))].slice(0, 24));
      }
      patch({ currentJobId: jobId });
    },
    [currentJob, patch],
  );

  const addRef = refs.add;
  const removeRef = refs.remove;
  // 参考画像を入れ替えるときに、その時点の一覧を読む（非同期の処理の途中で変わるため）
  const refIdsNow = useRef(form.refIds);
  useEffect(() => {
    refIdsNow.current = form.refIds;
  }, [form.refIds]);

  /** ジョブの条件（プロンプト・参考画像・縦横比・枚数・シードなど）を欄に戻す。alive が偽になったら途中でやめる */
  const applyJobConditions = useCallback(
    async (job: Job, alive: () => boolean = () => true) => {
      const p = job.params;
      patch({
        prompt: String(p.prompt ?? ""),
        promptJa: p.prompt_ja ? String(p.prompt_ja) : null,
        undoPrompt: null,
        ...fieldsFromParams(p.size, p.n ?? job.progress?.total ?? 1),
        seed: p.seed != null ? String(p.seed) : "",
        steps: p.steps != null ? String(p.steps) : "",
        cfg: p.cfg_scale != null ? String(p.cfg_scale) : "",
        negative: String(p.negative_prompt ?? ""),
      });
      const ids = job.ref_image_ids ?? [];
      const blobs = await Promise.all(
        ids.slice(0, MAX_REF_IMAGES).map((id) =>
          fetch(fileUrl(id), { credentials: "same-origin" })
            .then((r) => (r.ok ? r.blob() : null))
            .catch(() => null),
        ),
      );
      if (!alive()) return;
      const files = blobs.filter((b): b is Blob => !!b).map((b, i) => new File([b], `ref-${i + 1}`, { type: b.type }));
      for (const id of [...refIdsNow.current]) removeRef(id);
      if (files.length) await addRef(files);
    },
    [patch, addRef, removeRef],
  );

  /** 結果の 1 枚を消す（#70）。ジョブを読み直して結果から外し、拡大は次の画像へ（無ければ閉じる） */
  async function deleteResult(image: ViewerImage) {
    await api(`/api/images/${encodeURIComponent(image.id)}`, { method: "DELETE" });
    const jobId = viewing?.list.find((v) => v.id === image.id)?.jobId ?? currentJob?.id;
    if (jobId) {
      const fresh = await api<Job>(`/api/jobs/${encodeURIComponent(jobId)}`).catch(() => null);
      if (fresh) jobEvents().upsertJob(fresh);
    }
    setViewing((v) => {
      if (!v) return v;
      const list = v.list.filter((i) => i.id !== image.id);
      return list.length ? { list, index: Math.min(v.index, list.length - 1) } : null;
    });
  }

  /** 履歴から選んだリクエスト: 条件を欄に戻し、その結果を出す */
  async function openRequest(job: Job) {
    setErrors({});
    setNotice(null);
    switchJob(job.id);
    try {
      await applyJobConditions(job);
    } catch (e) {
      setNotice(describeError(e));
    }
  }

  /** 「＋ 新規」: 欄を空にする（縦横比・枚数は設定の既定値。前のリクエストは履歴に残る） */
  function newRequest() {
    for (const id of [...form.refIds]) removeRef(id);
    patch({
      prompt: "",
      promptJa: null,
      undoPrompt: null,
      negative: "",
      seed: "",
      steps: "",
      cfg: "",
      width: "",
      height: "",
      count: "",
      ...generateDefaults(),
    });
    switchJob(null);
    setErrors({});
    setNotice(null);
    promptRef.current?.focus();
  }

  // ?job= / ?from= を読み終えたら URL から外す
  const fromParam = search.get("from");
  const jobParam = search.get("job");
  useEffect(() => {
    if (!fromParam && !jobParam) return;
    let alive = true;
    (async () => {
      if (fromParam) {
        try {
          const job = jobFromEvent(await api<Job | { job: Job }>(`/api/jobs/${encodeURIComponent(fromParam)}`));
          if (job && alive) {
            await applyJobConditions(job, () => alive);
            if (alive) setNotice(null);
          }
        } catch (e) {
          if (alive) setNotice(describeError(e));
        }
      }
      if (alive) router.replace("/", { scroll: false });
    })();
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- URL の値が変わったときだけ
  }, [fromParam, jobParam]);

  // 貼り付けで参考画像を足す（文字の貼り付けはそのまま）
  useEffect(() => {
    function onPaste(e: ClipboardEvent) {
      const files = Array.from(e.clipboardData?.files ?? []).filter((f) => f.type.startsWith("image/"));
      if (files.length === 0) return;
      e.preventDefault();
      void addRef(files).then((dropped) => {
        if (dropped > 0) setErrors((er) => ({ ...er, refs: `参考画像は ${MAX_REF_IMAGES} 枚までです。` }));
      });
    }
    document.addEventListener("paste", onPaste);
    return () => document.removeEventListener("paste", onPaste);
  }, [addRef]);

  useEffect(() => () => translateAbort.current?.abort(), []);

  const { size, dims } = resolveSize(form.aspect, refs.items, customSize(form));
  const queueItems = events.queue?.items ?? [];
  // 送る前の「開始まで」は行列が空になるまでの目安。待っている自分のジョブには、その前の分だけ
  const startIn = events.queue ? events.queue.eta_seconds : null;
  const currentStartIn = currentJob?.status === "queued" ? jobStartIn(currentJob, queueItems) : null;
  const cfgValue = form.cfg.trim() ? Number(form.cfg) : defaults.cfg_scale;
  const refWarn = caps.adjustable_sampling && refs.items.length > refLimitHint(cfgValue);
  const busy = submitting || translating != null;

  async function addFiles(files: File[]) {
    const dropped = await refs.add(files);
    setErrors((er) => ({ ...er, refs: dropped > 0 ? `参考画像は ${MAX_REF_IMAGES} 枚までです。` : undefined }));
  }

  async function submit(override?: Partial<GenerateFormState>) {
    if (busy) return;
    const f = { ...form, ...override };
    const errs = validateForm(f, refs.items.length, caps);
    setErrors(errs);
    if (Object.keys(errs).length) {
      if (errs.prompt) promptRef.current?.focus();
      else if (errs.seed || errs.steps || errs.cfg || errs.width || errs.height || errs.count) setSheetOpen(true);
      return;
    }
    setSubmitting(true);
    setNotice(null);
    try {
      const body = buildGenerateBody(f, size, refs.items, caps);
      const res = await api<JobAccepted>("/api/jobs/generate", { method: "POST", body });
      const job: Job = { ...res.job, queue: res.job.queue ?? res.queue ?? null };
      jobEvents().upsertJob(job);
      switchJob(job.id);
      void jobEvents().refresh().catch(() => {});
    } catch (e) {
      if (e instanceof ApiError && e.kind === "invalid" && e.fields.length) setErrors(fieldErrors(e));
      setNotice(describeError(e));
    } finally {
      setSubmitting(false);
    }
  }

  /** 拡大画面の「もう 1 枚」: その画像のジョブの条件で 1 枚（seed を渡せばそのシードで） */
  async function again(seed: number | null) {
    const jobId = viewer?.jobId ?? form.currentJobId;
    if (!jobId) return;
    setSubmitting(true);
    setNotice(null);
    try {
      const job = jobFromEvent(await api<Job | { job: Job }>(`/api/jobs/${encodeURIComponent(jobId)}`));
      if (!job) throw new ApiError(404, "not_found", "");
      const p = job.params;
      const fd = new FormData();
      fd.set("prompt", String(p.prompt ?? ""));
      if (p.prompt_ja) fd.set("prompt_ja", String(p.prompt_ja));
      fd.set("size", String(p.size ?? size));
      fd.set("n", "1");
      // ステップ数・CFG・ネガティブプロンプトは、いまのモデルが使えるときだけ（#92）
      if (caps.adjustable_sampling && p.steps != null) fd.set("steps", String(p.steps));
      if (caps.adjustable_sampling && p.cfg_scale != null) fd.set("cfg_scale", String(p.cfg_scale));
      if (caps.negative_prompt && p.negative_prompt) fd.set("negative_prompt", String(p.negative_prompt));
      if (seed != null) fd.set("seed", String(seed));
      for (const id of job.ref_image_ids ?? []) fd.append("ref_image_ids[]", id);
      const res = await api<JobAccepted>("/api/jobs/generate", { method: "POST", body: fd });
      jobEvents().upsertJob(res.job);
      setViewing(null);
      switchJob(res.job.id);
    } catch (e) {
      setViewing(null);
      setNotice(describeError(e));
    } finally {
      setSubmitting(false);
    }
  }

  async function translate(target: TranslateTarget) {
    const text = form.prompt.trim();
    if (!text) {
      setErrors((er) => ({ ...er, prompt: "訳す文を入れてください。" }));
      promptRef.current?.focus();
      return;
    }
    const abort = new AbortController();
    translateAbort.current = abort;
    setTranslating(target);
    setNotice(null);
    try {
      const res = await api<JobAccepted | { text: string }>("/api/jobs/translate", {
        method: "POST",
        json: { text, target },
        signal: abort.signal,
      });
      let translated: string | undefined;
      if ("text" in res && typeof res.text === "string") {
        translated = res.text;
      } else if ("job" in res) {
        jobEvents().upsertJob(res.job);
        const done =
          res.job.status === "done" ? res.job : await waitForJob(res.job.id, { signal: abort.signal });
        if (done.status !== "done") throw new ApiError(500, done.error?.kind ?? "unknown", "");
        translated = typeof done.result?.text === "string" ? done.result.text : undefined;
      }
      if (!translated) throw new ApiError(500, "unknown", "");
      const original = form.prompt;
      setForm((f) => ({
        ...f,
        undoPrompt: original,
        prompt: translated,
        promptJa: target === "en" ? original : null,
      }));
      setErrors((er) => ({ ...er, prompt: undefined }));
    } catch (e) {
      if ((e as Error)?.name !== "AbortError") setNotice(describeError(e));
    } finally {
      if (translateAbort.current === abort) translateAbort.current = null;
      setTranslating(null);
    }
  }

  function undoTranslate() {
    if (form.undoPrompt == null) return;
    patch({ prompt: form.undoPrompt, undoPrompt: null, promptJa: null });
  }

  async function cancel() {
    if (!currentJob) return;
    setCancelling(true);
    try {
      const res = await api<Job | { job: Job } | undefined>(`/api/jobs/${encodeURIComponent(currentJob.id)}/cancel`, {
        method: "POST",
      });
      const job = jobFromEvent(res);
      if (job) jobEvents().upsertJob(job);
      else jobEvents().upsertJob({ ...currentJob, cancel_requested: true });
    } catch (e) {
      setNotice(describeError(e));
    } finally {
      setCancelling(false);
    }
  }

  async function retry() {
    if (!currentJob) return;
    const kind = currentJob.error?.kind;
    if (currentJob.status === "failed" && kind && needsNewConditions(kind)) {
      // 条件を直す必要がある。欄の値はそのままなので、送り直すだけにしない
      promptRef.current?.focus();
      setNotice(errorMessage(kind));
      return;
    }
    setSubmitting(true);
    try {
      const res = await api<JobAccepted>(`/api/jobs/${encodeURIComponent(currentJob.id)}/retry`, { method: "POST" });
      jobEvents().upsertJob(res.job);
      switchJob(res.job.id);
    } catch (e) {
      setNotice(describeError(e));
    } finally {
      setSubmitting(false);
    }
  }

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      void submit();
    }
  }

  const promptLen = [...form.prompt].length;
  const count = effectiveCount(form);
  const estimate = `${count} 枚 · 目安 ${formatAbout(count * perImage)}`;
  // 「この条件で N 枚。いまの待ち行列は M 件。目安 X 秒」（ui-requirements 5.1 節の送る前の確認）
  const startText =
    startIn == null
      ? ""
      : `待ち行列 ${queueItems.length} 件 · ${startIn > 0 ? `開始まで ${formatAbout(startIn)}` : "すぐに始まります"}`;
  const translateButtons = (
    <>
      <Button variant="ghost" size="sm" disabled={busy} onClick={() => translate("en")}>
        日本語 → 英語
      </Button>
      <Button variant="ghost" size="sm" disabled={busy} onClick={() => translate("ja")}>
        英語 → 日本語
      </Button>
    </>
  );

  return (
    <div className={styles.screen} onKeyDown={onKeyDown}>
      <form
        className={styles.panel}
        aria-label="生成の条件"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <div className={styles.panelBody}>
          <RequestHistory
            kind="generate"
            currentJobId={form.currentJobId}
            onSelect={(job) => void openRequest(job)}
            onNew={newRequest}
            onDeleted={(id) => {
              if (id === form.currentJobId) newRequest();
            }}
            disabled={submitting}
          />
          {/* プロンプト */}
          <div>
            <div className={cx(styles.labelRow, styles.pcOnly)}>
              <label htmlFor={promptId}>プロンプト</label>
              <span className="muted mono">{promptLen}</span>
            </div>
            <div className={cx(styles.promptBox, errors.prompt && styles.promptBoxInvalid)}>
              <TextArea
                ref={promptRef}
                id={promptId}
                aria-label="プロンプト"
                rows={6}
                className={styles.prompt}
                value={form.prompt}
                readOnly={translating != null}
                invalid={!!errors.prompt}
                aria-describedby={errors.prompt ? `${promptId}-error` : undefined}
                placeholder="作りたい画像を日本語か英語で書いてください"
                onChange={(e) => {
                  const prompt = e.currentTarget.value;
                  patch(prompt.trim() ? { prompt } : { prompt, promptJa: null, undoPrompt: null });
                  if (errors.prompt) setErrors((er) => ({ ...er, prompt: undefined }));
                }}
              />
              {/* 翻訳は text encoder に文章を作らせるので、作れないモデル（MiniMax-H3-Image）では出さない（#92） */}
              {caps.text_generation ? (
                <div className={styles.promptTools}>
                  {translateButtons}
                  <Button variant="ghost" size="sm" disabled={busy || form.undoPrompt == null} onClick={undoTranslate}>
                    戻す
                  </Button>
                  {translating ? <Spinner label="翻訳中" showLabel className={styles.translating} /> : null}
                </div>
              ) : null}

              {/* モバイル: カードの中に参考画像と条件の行 */}
              <div className={styles.mobileRows}>
                <div className={styles.mobileRow}>
                  <span className={styles.mobileRowLabel} id={`${refsLabelId}-m`}>
                    参考画像
                  </span>
                  <RefImages
                    items={refs.items}
                    onAdd={addFiles}
                    onRemove={refs.remove}
                    onMove={refs.move}
                    compact
                    disabled={submitting}
                    labelledBy={`${refsLabelId}-m`}
                  />
                </div>
                <button type="button" className={styles.mobileRow} onClick={() => setSheetOpen(true)} aria-haspopup="dialog">
                  <span className={styles.mobileRowLabel}>条件</span>
                  <span className="mono">{optionsSummary(form)}</span>
                  <svg className={styles.chevron} width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                    <path d="M9 6l6 6-6 6" />
                  </svg>
                </button>
              </div>
            </div>
            {errors.prompt ? (
              <p id={`${promptId}-error`} className={styles.errorText}>
                {errors.prompt}
              </p>
            ) : null}
            {errors.refs ? <p className={cx(styles.errorText, styles.mobileOnlyBlock)}>{errors.refs}</p> : null}
          </div>

          {/* PC: 参考画像 */}
          <div className={styles.pcOnly}>
            <div className={styles.labelRow}>
              <span id={refsLabelId}>参考画像</span>
              <span className="muted mono">
                {refs.items.length} / {MAX_REF_IMAGES}
              </span>
            </div>
            <RefImages
              items={refs.items}
              onAdd={addFiles}
              onRemove={refs.remove}
              onMove={refs.move}
              disabled={submitting}
              labelledBy={refsLabelId}
            />
            {errors.refs ? <p className={styles.errorText}>{errors.refs}</p> : null}
            {caps.adjustable_sampling ? (
              <p className={cx(styles.hint, refWarn && styles.warnText)}>
                最後の画像が縦横比を決めます · CFG {cfgValue > 1 ? cfgValue.toFixed(1) : "1.0"} では{" "}
                {refLimitHint(cfgValue)} 枚までが目安
                {refWarn ? "（VRAM が足りなくなるかもしれません）" : ""}
              </p>
            ) : (
              <p className={styles.hint}>
                最後の画像が縦横比を決めます · プロンプトでは並べた順に {"<Picture 1>"}、{"<Picture 2>"} … と書いて指します
              </p>
            )}
          </div>

          {/* PC: 条件 */}
          <div className={styles.pcOnly}>
            <Options form={form} onChange={patch} errors={errors} dims={dims} defaults={defaults} variant="panel" />
          </div>
        </div>

        <div className={styles.submitBar}>
          {notice ? (
            <Notice tone="err" className={styles.notice}>
              {notice}
            </Notice>
          ) : null}
          {server?.state === "stopped" ? (
            <p className={cx(styles.hint, styles.warnText)}>生成サーバーが止まっています。送ったジョブは失敗するので、起動後にジョブの画面から「やり直す」で送り直してください。</p>
          ) : null}
          <div className={styles.estimate}>
            <span>{estimate}</span>
            <span>{startText}</span>
          </div>
          <Button type="submit" variant="primary" size="lg" block disabled={submitting} aria-busy={submitting || undefined}>
            {submitting ? "送信中" : "生成する"}
            <span className={styles.pcOnlyInline}>
              <ButtonHint>Ctrl ↵</ButtonHint>
            </span>
          </Button>
        </div>
      </form>

      <ResultPane
        job={currentJob}
        startIn={currentStartIn}
        perImage={perImage}
        recent={recent}
        cancelling={cancelling}
        onCancel={cancel}
        onRetry={retry}
        onOpen={(img, list) => {
          const withJob = list.map((v) => ({ ...v, jobId: (v as ViewerImage & { jobId?: string }).jobId ?? currentJob?.id }));
          setViewing({ list: withJob, index: Math.max(0, list.findIndex((v) => v.id === img.id)) });
        }}
      />

      <OptionsSheet
        open={sheetOpen}
        onClose={() => setSheetOpen(false)}
        form={form}
        onChange={patch}
        onReset={() =>
          patch({
            ...generateDefaults(),
            width: "",
            height: "",
            count: "",
            seed: "",
            steps: "",
            cfg: "",
            negative: "",
          })
        }
        errors={errors}
        dims={dims}
        defaults={defaults}
      />
      <ImageViewer
        images={viewing?.list ?? []}
        index={viewing?.index ?? null}
        onIndex={(index) => setViewing((v) => (v ? { ...v, index } : v))}
        onClose={() => setViewing(null)}
        onAgain={again}
        onDelete={deleteResult}
        busy={submitting}
      />
    </div>
  );
}
