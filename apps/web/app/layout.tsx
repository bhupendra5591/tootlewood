import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Tootlewood",
  description: "AI video generation, safely.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-50 text-slate-900">{children}</body>
    </html>
  );
}
