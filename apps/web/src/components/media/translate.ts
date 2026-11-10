"use client";

// 翻訳ボタン（日本語 → 英語・英語 → 日本語・戻す）の処理。生成画面の translate と同じ流れ:
// POST /api/jobs/translate → ジョブが終わるまで待つ → result.text。編集の指示に使う。

import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { jobEvents, waitForJob } from "@/lib/events";
import type { JobAccepted, TranslateTarget } from "@/lib/types";

export async function translateText(text: string, target: TranslateTarget, signal?: AbortSignal): Promise<string> {
  const res = await api<JobAccepted | { text: string }>("/api/jobs/translate", {
    method: "POST",
    json: { text, target },
    signal,
  });
  if ("text" in res && typeof res.text === "string") return res.text;
  if ("job" in res) {
    jobEvents().upsertJob(res.job);
    const done = res.job.status === "done" ? res.job : await waitForJob(res.job.id, { signal });
    if (done.status !== "done") throw new ApiError(500, done.error?.kind ?? "unknown", "");
    if (typeof done.result?.text === "string" && done.result.text) return done.result.text;
  }
  throw new ApiError(500, "unknown", "");
}

/** 訳している向き（訳していなければ null）と、訳す関数。画面を離れたら止める。 */
export function useTranslator() {
  const [translating, setTranslating] = useState<TranslateTarget | null>(null);
  const abort = useRef<AbortController | null>(null);
  useEffect(() => () => abort.current?.abort(), []);

  const translate = useCallback(async (text: string, target: TranslateTarget): Promise<string | null> => {
    abort.current?.abort();
    const ctl = new AbortController();
    abort.current = ctl;
    setTranslating(target);
    try {
      return await translateText(text, target, ctl.signal);
    } catch (e) {
      if ((e as Error)?.name === "AbortError") return null;
      throw e;
    } finally {
      if (abort.current === ctl) {
        abort.current = null;
        setTranslating(null);
      }
    }
  }, []);

  return { translating, translate };
}
