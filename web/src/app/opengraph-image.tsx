import { ImageResponse } from "next/og";

// The preview image shown when a PropertyCheck AI link is shared (WhatsApp, LinkedIn, X, Slack...).
export const alt = "PropertyCheck AI: property intelligence for India";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function Image() {
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", justifyContent: "space-between", padding: 72, background: "linear-gradient(135deg, #042f2e 0%, #0f766e 100%)", color: "white", fontFamily: "sans-serif" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
          <svg width="72" height="72" viewBox="0 0 32 32">
            <rect width="32" height="32" rx="8" fill="#ffffff" />
            <path d="M8 21.5 16 9l8 12.5" fill="none" stroke="#0f766e" strokeWidth="2.4" strokeLinejoin="round" />
            <path d="m12.5 20 2.6 2.6 4.6-5" fill="none" stroke="#14b8a6" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          <div style={{ fontSize: 40, fontWeight: 700 }}>PropertyCheck AI</div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
          <div style={{ fontSize: 64, fontWeight: 700, lineHeight: 1.1, maxWidth: 960 }}>Check any property in India before you buy or lend</div>
          <div style={{ fontSize: 30, color: "#99f6e4" }}>Land records · 30-year title chain · Risk and fraud scoring · AI assistant</div>
        </div>
      </div>
    ),
    size,
  );
}
