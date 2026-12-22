import type { Metadata } from "next";
import type { ReactNode } from "react";

import { Footer } from "@/components/layout/Footer";
import { Header } from "@/components/layout/Header";
import { appConfig } from "@/lib/config";

import "./globals.css";

export const metadata: Metadata = {
  title: `${appConfig.appName} — Verified Islamic Knowledge Platform`,
  description:
    "Foundational web interface for a curated, reference-traceable Islamic knowledge platform.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="flex min-h-screen flex-col antialiased">
        <Header />
        <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-10 sm:px-6 lg:px-8">
          {children}
        </main>
        <Footer />
      </body>
    </html>
  );
}
