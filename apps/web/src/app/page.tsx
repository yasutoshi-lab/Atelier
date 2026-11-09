import styles from "./page.module.css";

export default function Home() {
  return (
    <main className={styles.main}>
      <div>
        <h1 className={styles.title}>Atelier with Qwen</h1>
        <p className={styles.status}>準備中</p>
      </div>
    </main>
  );
}
