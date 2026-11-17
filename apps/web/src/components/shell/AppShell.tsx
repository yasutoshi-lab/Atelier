"use client";

// (app) の枠。アイコン列（PC）・ヘッダー・中身・フッター・タブバー（モバイル）。
// ヘッダーの中身の部品は src/components/header/ にあり、担当が分かれている（README）。

import { useModel } from "@/lib/model";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { QueueIndicator } from "@/components/header/QueueIndicator";
import { RefreshButton } from "@/components/header/RefreshButton";
import { ServerStatus } from "@/components/header/ServerStatus";
import { SessionNotice } from "@/components/header/SessionNotice";
import styles from "./AppShell.module.css";
import { HeaderSlotContext } from "./HeaderActions";
import { JobNotifier } from "./JobNotifier";
import { titleFor } from "./nav";
import { Rail } from "./Rail";
import { TabBar } from "./TabBar";

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [slot, setSlot] = useState<HTMLElement | null>(null);

  return (
    <HeaderSlotContext.Provider value={slot}>
      <div className={styles.shell}>
        <Rail />
        <div className={styles.main}>
          <SessionNotice />
          <header className={styles.header}>
            <h1 className={styles.title}>{titleFor(pathname)}</h1>
            <span className={styles.pcOnly}>
              <span className={styles.divider} aria-hidden="true" />
            </span>
            <span className={styles.pcOnly}>
              <ServerStatus />
            </span>
            <div className={styles.headerEnd}>
              <div ref={setSlot} className={styles.slot} />
              <span className={styles.pcOnly}>
                <QueueIndicator />
              </span>
              <span className={styles.mobileOnly}>
                <ServerStatus compact />
                <RefreshButton />
              </span>
            </div>
          </header>
          <main className={styles.content}>{children}</main>
          <footer className={styles.footer}>
            <LicenseNote />
          </footer>
        </div>
        <TabBar />
        <JobNotifier />
      </div>
    </HeaderSlotContext.Provider>
  );
}

/**
 * フッターのライセンスの 1 行。動いているモデルのライセンスに合わせる（#92）。
 * MiniMax-H3-Image の条件（地域・第三者への提供など）の扱いは #94 で専門家に確認中なので、名前と条文へのリンクだけを出す。
 */
function LicenseNote() {
  const { caps } = useModel();
  if (caps.model_type === "qwen") return <>モデルと生成物は Qwen Research License に従い、非商用に限ります。</>;
  return (
    <>
      モデルと生成物は{" "}
      <a href={caps.license_url} target="_blank" rel="noreferrer">
        {caps.license_name}
      </a>{" "}
      に従います。利用できる地域などの条件は、条文を確認してください。
    </>
  );
}
