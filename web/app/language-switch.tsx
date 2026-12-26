"use client";
import { Globe } from "lucide-react";
import { useLanguage } from "./language";

const targets = {
  en: { code: "zh-CN", name: "中文" },
  "zh-CN": { code: "en", name: "English" },
} as const;

export function LanguageSwitch() {
  const { locale, t, setLocale } = useLanguage();
  const target = targets[locale];
  return (
    <button
      className="language-switch"
      type="button"
      title={t("switchLabel")}
      aria-label={target.name + " · " + t("switchLabel")}
      onClick={() => setLocale(target.code)}
    >
      <Globe aria-hidden="true" />
      <span lang={target.code}>{target.name}</span>
    </button>
  );
}
