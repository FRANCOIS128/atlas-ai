"use client";
import Link from "next/link";
import { useLanguage } from "./language";

export default function NotFound() {
  const { t } = useLanguage();
  return (
    <main className="empty full">
      <h1>{t("pageMissing")}</h1>
      <Link href="/">{t("backToAtlas")}</Link>
    </main>
  );
}
