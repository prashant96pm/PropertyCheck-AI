"use client";
import "./globals.css";
import { I18nProvider } from "@/lib/i18n";
import { ErrorView } from "./ErrorView";

// Replaces the root layout when it fails, so it brings its own <html>, styles and language provider.
export default function GlobalError({ error, retry }: { error: unknown; retry: () => void }) {
  return (
    <html lang="en">
      <body>
        <title>PropertyCheck AI</title>
        <I18nProvider><ErrorView error={error} retry={retry} /></I18nProvider>
      </body>
    </html>
  );
}
