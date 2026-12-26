import "./global.css";
import { LanguageSwitch } from "./language-switch";
import type { Metadata } from "next";
import { cookies } from "next/headers";
import { preference, resolveLocale, translate } from "../lib/i18n";
import { LanguageProvider } from "./language";

async function initialLocale() {
  return resolveLocale((await cookies()).get(preference)?.value);
}

export async function generateMetadata(): Promise<Metadata> {
  const locale = await initialLocale();
  return {
    title: translate(locale, "pageTitle"),
    description: translate(locale, "description"),
  };
}
export default async function Layout({
  children,
}: {
  children: React.ReactNode;
}) {
  const locale = await initialLocale();
  return (
    <html lang={locale}>
      <body>
        <LanguageProvider initial={locale}>
          <LanguageSwitch />
          {children}
        </LanguageProvider>
      </body>
    </html>
  );
}
