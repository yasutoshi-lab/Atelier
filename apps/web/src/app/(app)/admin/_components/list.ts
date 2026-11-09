/** 一覧の応答を配列にする（配列そのものでも、{ users: [...] } のような包みでも受ける）。 */
export function listFrom<T>(data: unknown, key: string): T[] {
  if (Array.isArray(data)) return data as T[];
  if (data && typeof data === "object") {
    const v = (data as Record<string, unknown>)[key] ?? (data as Record<string, unknown>).items;
    if (Array.isArray(v)) return v as T[];
  }
  return [];
}
