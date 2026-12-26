"use client";
import { useLanguage } from "./language";

export default function ErrorView({ reset }: { reset: () => void }) {
  const { t } = useLanguage();
  return (
    <main className="empty full" role="alert">
      <h1>{t("loadFailure")}</h1>
      <button className="primary" onClick={reset}>
        {t("retry")}
      </button>
    </main>
  );
}
