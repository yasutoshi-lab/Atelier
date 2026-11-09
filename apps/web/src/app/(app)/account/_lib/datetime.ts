// 日時の書式（アカウント・管理・招待の画面）。Intl で書式化する（ui-requirements 6.4）。
// 「いま」「今日 09:12」「11/04 18:40」の 3 通り（mocks/pc/08 のセッション一覧）。

const TIME = new Intl.DateTimeFormat("ja-JP", { hour: "2-digit", minute: "2-digit", hour12: false });
const MONTH_DAY = new Intl.DateTimeFormat("ja-JP", { month: "2-digit", day: "2-digit" });
const FULL = new Intl.DateTimeFormat("ja-JP", { year: "numeric", month: "2-digit", day: "2-digit" });

function parse(iso: string | null | undefined): Date | null {
  if (!iso) return null;
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? null : d;
}

function sameDay(a: Date, b: Date) {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
}

/** 最後に使った・最後のログイン。1 分以内は「いま」、今日は「今日 HH:MM」、ほかは「MM/DD HH:MM」。 */
export function formatRecent(iso: string | null | undefined, now: Date = new Date()): string {
  const d = parse(iso);
  if (!d) return "—";
  if (Math.abs(now.getTime() - d.getTime()) < 60_000) return "いま";
  if (sameDay(d, now)) return `今日 ${TIME.format(d)}`;
  return `${MONTH_DAY.format(d)} ${TIME.format(d)}`;
}

/** 期限など（「11/16」。年が違えば「2027/01/05」）。 */
export function formatDate(iso: string | null | undefined, now: Date = new Date()): string {
  const d = parse(iso);
  if (!d) return "—";
  return d.getFullYear() === now.getFullYear() ? MONTH_DAY.format(d) : FULL.format(d);
}

/** 残り時間（分）。期限切れは 0。 */
export function minutesLeft(iso: string | null | undefined, now: Date = new Date()): number | null {
  const d = parse(iso);
  if (!d) return null;
  return Math.max(0, Math.ceil((d.getTime() - now.getTime()) / 60_000));
}
