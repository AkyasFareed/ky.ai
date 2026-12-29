import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

import { Footer } from "@/components/layout/Footer";
import { Header } from "@/components/layout/Header";
import { TopBar } from "@/components/layout/TopBar";
import { appConfig } from "@/lib/config";

import "./globals.css";

export const metadata: Metadata = {
  title: `${appConfig.appName} — Tanya Fiqih dari Kitab`,
  description:
    "Ky.ai membantu mencari rujukan kitab fiqih madzhab Syafi'i dengan kutipan yang bisa dicek. Ky.ai mengutip kitab, bukan berfatwa.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="id">
      <body className="ky-backdrop min-h-screen antialiased">
        <a
          href="#konten-utama"
          className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-[var(--surface-card)] focus:px-3 focus:py-2"
        >
          Langsung ke isi halaman
        </a>
        <Header />
        <div className="flex min-h-screen flex-col md:pl-64">
          <TopBar />
          <main
            id="konten-utama"
            className="mx-auto w-full max-w-5xl flex-1 px-4 py-6 sm:px-6 sm:py-8 lg:px-10"
          >
            {children}
          </main>
          <Footer />
        </div>
      </body>
    </html>
  );
}
