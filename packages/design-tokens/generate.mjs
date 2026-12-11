import { readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const tokens = JSON.parse(readFileSync(resolve(here, "tokens.json"), "utf8"));

const cssLines = [
  "/* Auto-generated from tokens.json — do not edit manually. */",
  ":root {",
  ...Object.entries(tokens.color).map(([k, v]) => `  --color-${k}: ${v};`),
  "",
  `  --font-display: "${tokens.font.display}", serif;`,
  `  --font-body: "${tokens.font.body}", sans-serif;`,
  `  --font-arabic: "${tokens.font.arabic}", sans-serif;`,
  "",
  ...Object.entries(tokens.radius).map(([k, v]) => `  --radius-${k}: ${v};`),
  "",
  ...Object.entries(tokens.space).map(([k, v]) => `  --space-${k}: ${v};`),
  "}",
  "",
];

writeFileSync(resolve(here, "tokens.css"), cssLines.join("\n"), "utf8");

const tsContent = `// Auto-generated from tokens.json — do not edit manually.

export const tokens = ${JSON.stringify(tokens, null, 2)} as const;

export type DesignTokens = typeof tokens;
export type ColorToken = keyof typeof tokens.color;
export type FontToken = keyof typeof tokens.font;
export type RadiusToken = keyof typeof tokens.radius;
export type SpaceToken = keyof typeof tokens.space;
`;

writeFileSync(resolve(here, "tokens.ts"), tsContent, "utf8");
