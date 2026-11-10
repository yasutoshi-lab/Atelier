"use client";

import { useState } from "react";
import { EmptyState, Notice, Spinner, TabPanel, Tabs } from "@/components/ui";
import { errorMessage } from "@/lib/errors";
import { useMe } from "@/lib/me";
import { AccessTab } from "./AccessTab";
import { UsersTab } from "./UsersTab";
import styles from "./Admin.module.css";

type Tab = "users" | "access" | "queue" | "usage" | "server";

const TABS: Array<{ value: Tab; label: string }> = [
  { value: "users", label: "利用者" },
  { value: "access", label: "ログインできる人" },
  { value: "queue", label: "待ち行列" },
  { value: "usage", label: "使用量と上限" },
  { value: "server", label: "サーバー" },
];

export function AdminView() {
  const { data: me, isLoading } = useMe();
  const [tab, setTab] = useState<Tab>("users");

  if (isLoading) {
    return (
      <div className={styles.page}>
        <Spinner label="読み込み中" showLabel />
      </div>
    );
  }
  if (me && me.user.role !== "admin") {
    return (
      <div className={styles.page}>
        <Notice tone="err">{errorMessage("forbidden")}</Notice>
      </div>
    );
  }

  return (
    <div className={styles.wrap}>
      <div className={styles.tabs}>
        <Tabs label="管理" idPrefix="admin" items={TABS} value={tab} onChange={setTab} />
      </div>
      <div className={styles.page}>
        <TabPanel idPrefix="admin" value="users" hidden={tab !== "users"}>
          {tab === "users" ? <UsersTab currentUserId={me?.user.id} /> : null}
        </TabPanel>
        <TabPanel idPrefix="admin" value="access" hidden={tab !== "access"}>
          {tab === "access" ? <AccessTab /> : null}
        </TabPanel>
        {(["queue", "usage", "server"] as const).map((t) => (
          <TabPanel key={t} idPrefix="admin" value={t} hidden={tab !== t}>
            <EmptyState title="準備中" description="この欄は、ジョブとサーバーの機能と一緒に使えるようになります。" />
          </TabPanel>
        ))}
      </div>
    </div>
  );
}
