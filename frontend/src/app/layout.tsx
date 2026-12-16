import type { Metadata } from "next";
// The fonts ship with the app (no request to Google Fonts at build or run time).
import "@fontsource-variable/golos-text";
import "@fontsource-variable/unbounded";
import "./globals.css";

export const metadata: Metadata = {
  title: "MedGuard",
  description: "Проверка безопасности назначений",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="ru">
      <body>{children}</body>
    </html>
  );
}
