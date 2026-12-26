"use client";
import {
  createContext,
  useContext,
  useMemo,
  useState,
  useLayoutEffect,
  type ReactNode,
} from "react";
import {
  formatters,
  preference,
  translate,
  type Locale,
  type Translate,
} from "../lib/i18n";
type Language = ReturnType<typeof formatters> & {
  locale: Locale;
  t: Translate;
  setLocale: (locale: Locale) => void;
};
const LanguageContext = createContext<Language | null>(null);
export function useLanguage() {
  const value = useContext(LanguageContext);
  if (!value) throw new Error("LanguageProvider is required");
  return value;
}
export function LanguageProvider({
  initial,
  children,
}: {
  initial: Locale;
  children: ReactNode;
}) {
  const [locale, select] = useState(initial);
  const value = useMemo<Language>(
    () => ({
      locale,
      ...formatters(locale),
      t: (key, values) => translate(locale, key, values),
      setLocale(next) {
        document.cookie =
          preference +
          "=" +
          next +
          "; Path=/; Max-Age=31536000; SameSite=Lax" +
          (location.protocol === "https:" ? "; Secure" : "");
        select(next);
      },
    }),
    [locale],
  );
  useLayoutEffect(() => {
    document.documentElement.lang = locale;
    document.title = value.t("pageTitle");
    document
      .querySelector('meta[name="description"]')
      ?.setAttribute("content", value.t("description"));
  }, [value, locale]);
  return (
    <LanguageContext.Provider value={value}>
      {children}
    </LanguageContext.Provider>
  );
}
