"use client";

/** Last-resort screen if even the root layout fails. Production hides error details. */
export default function GlobalError({ retry }: { error: unknown; retry: () => void }) {
  return (
    <html lang="en">
      {/* Inline styles: when the root layout fails, the app stylesheet may not be loaded. */}
      <body
        style={{
          fontFamily: "-apple-system, BlinkMacSystemFont, system-ui, sans-serif",
          padding: "4rem 1rem",
          textAlign: "center",
          colorScheme: "light dark",
        }}
      >
        <p>Something went wrong while loading DropGenius.</p>
        <button type="button" onClick={retry} style={{ marginTop: "1rem", padding: "0.5rem 1rem" }}>
          Retry
        </button>
      </body>
    </html>
  );
}
