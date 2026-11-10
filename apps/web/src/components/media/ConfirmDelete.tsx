"use client";

// 削除の確認（#70）。画像 1 枚・リクエスト 1 件のどちらも、元に戻せないので必ずこの確認を出す。

import { Button, Dialog } from "@/components/ui";

export function ConfirmDelete({
  open,
  title,
  busy,
  onCancel,
  onConfirm,
  children,
}: {
  open: boolean;
  title: string;
  busy?: boolean;
  onCancel: () => void;
  onConfirm: () => void;
  children: React.ReactNode;
}) {
  return (
    <Dialog
      open={open}
      onClose={onCancel}
      title={title}
      actions={
        <>
          <Button onClick={onCancel}>キャンセル</Button>
          <Button variant="danger" disabled={busy} onClick={onConfirm} data-testid="confirm-delete">
            削除する
          </Button>
        </>
      }
    >
      {children}
    </Dialog>
  );
}

/** リクエストを消すときの説明（画像の数・お気に入りの数）。 */
export function requestDeleteText(images: number, favorites: number): string {
  const what = images > 0 ? `このリクエストで作った画像 ${images} 枚（ファイルも）と説明文` : "このリクエストの説明文・訳文";
  const fav = favorites > 0 ? `お気に入りの ${favorites} 枚も消えます。` : "";
  return `${what}を消します。${fav}ほかのリクエストで使っていない参考画像も消します。元に戻せません。`;
}
