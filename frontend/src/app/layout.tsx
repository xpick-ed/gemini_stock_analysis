import type { Metadata, Viewport } from "next";
import "./globals.css";

const basePath = process.env.NEXT_PUBLIC_BASE_PATH || "";

export const metadata: Metadata = {
  title: "台股智庫 AlphaTW｜頂尖分析師・股癌觀點・十年量化策略回測",
  description:
    "隨時即時更新台股頂尖分析師、股癌 Gooaye、財經 KOL 與三大法人潛力飆股共識，並提供近十年（2016-2026）五大台股投資策略真實數據迴歸回測。",
  manifest: `${basePath}/manifest.json`,
  appleWebApp: {
    capable: true,
    statusBarStyle: "black-translucent",
    title: "台股智庫",
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  maximumScale: 1,
  themeColor: "#080c14",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="zh-Hant">
      <body className="min-h-screen bg-[#080c14] text-slate-100 antialiased selection:bg-amber-500/30">
        {children}
      </body>
    </html>
  );
}
