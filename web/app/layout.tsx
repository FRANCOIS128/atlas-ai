import "./global.css";
import type { Metadata } from "next";
export const metadata: Metadata = {
  title: "Atlas AI · 阅读工作区",
  description: "阅读本机资料，核对每一处引用。",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}
