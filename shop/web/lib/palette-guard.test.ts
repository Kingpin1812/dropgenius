import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

// Phase 12b: DropShop uses the same design tokens as the dashboard (app/globals.css), never raw palette colours,
// so every screen follows dark mode. Each migrated folder or file is added here; at the end
// this covers all of app/ and components/.
export const MIGRATED: string[] = ["app", "components", "lib/ui.ts"];

const ROOT = fileURLToPath(new URL("..", import.meta.url));
const RAW =
  /\b(?:bg|text|border|ring|divide|from|to|via|fill|stroke|outline|placeholder|decoration|accent|shadow)-(?:stone|gray|zinc|neutral|slate|red|emerald|green|amber|yellow|sky|blue|orange)-\d{2,3}\b|\b(?:bg|text)-(?:white|black)\b/;
// Base classes only: `hover:bg-fill` next to `text-label-2` is a hover state, not a pill.
const LOW_CONTRAST =
  /(?<![\w:-])bg-fill\b[^"`]*(?<![\w:-])text-label-2\b|(?<![\w:-])text-label-2\b[^"`]*(?<![\w:-])bg-fill\b/;

function sourceFiles(path: string): string[] {
  const full = join(ROOT, path);
  if (statSync(full).isFile()) return [full];
  return readdirSync(full).flatMap((name) => {
    const child = join(path, name);
    if (statSync(join(ROOT, child)).isDirectory()) return sourceFiles(child);
    const isSource = /\.(tsx?|css)$/.test(name) && !/\.test\.tsx?$/.test(name);
    return isSource ? [join(ROOT, child)] : [];
  });
}

function linesMatching(pattern: RegExp): string[] {
  return MIGRATED.flatMap(sourceFiles).flatMap((file) =>
    readFileSync(file, "utf8")
      .split("\n")
      .flatMap((line, i) =>
        pattern.test(line) ? [`${relative(ROOT, file)}:${i + 1}: ${line.trim()}`] : [],
      ),
  );
}

describe("palette guard", () => {
  it("migrated files use design tokens, never raw palette colours", () => {
    expect(linesMatching(RAW)).toEqual([]);
  });

  // Secondary text on the fill colour is 4.15:1 in light mode: below AA for small text.
  it("never puts secondary text on the fill colour (bg-fill + text-label-2)", () => {
    expect(linesMatching(LOW_CONTRAST)).toEqual([]);
  });

  // `none` inside the shadow list voids the whole box-shadow, focus ring included, so a card
  // that is also a link (product tiles, order cards) would lose its ring in dark mode.
  it("never sets --card-shadow to none (it would erase focus rings on cards)", () => {
    const css = readFileSync(join(ROOT, "app/globals.css"), "utf8");
    expect(css).not.toMatch(/--card-shadow:\s*none/);
  });

  it("globals.css defines the tokens and the type scale", () => {
    const css = readFileSync(join(ROOT, "app/globals.css"), "utf8");
    for (const token of ["--color-surface", "--color-label-2", "--text-title1", "--color-accent-fill"]) {
      expect(css).toContain(token);
    }
  });
});
