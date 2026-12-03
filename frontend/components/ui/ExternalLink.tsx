import { LINK } from "@/lib/ui";

function isWebUrl(href: string): boolean {
  try {
    const { protocol } = new URL(href);
    return protocol === "http:" || protocol === "https:";
  } catch {
    return false;
  }
}

/** Link to an outside page. Anything that is not an http(s) URL (e.g. `javascript:`)
 * is shown as plain text, never as a link. */
export function ExternalLink({ href, children }: { href: string; children: React.ReactNode }) {
  if (!isWebUrl(href)) return <span className="[overflow-wrap:anywhere]">{children}</span>;
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className={`${LINK} font-medium [overflow-wrap:anywhere]`}
    >
      {children}
    </a>
  );
}
