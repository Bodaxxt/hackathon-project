// Auto-generated from tokens.json — do not edit manually.

export const tokens = {
  color: {
    soil: "#5C4033",
    wheat: "#D4A574",
    olive: "#6B7F3A",
    sky: "#A8C5DA",
    cream: "#F5F1E8",
    ink: "#1F1B16",
    muted: "#8A7E70",
    danger: "#B5443B",
    success: "#4F7A3E",
  },
  font: {
    display: "Fraunces",
    body: "Inter",
    arabic: "IBM Plex Sans Arabic",
  },
  radius: {
    sm: "6px",
    md: "10px",
    lg: "16px",
  },
  space: {
    "1": "4px",
    "2": "8px",
    "3": "12px",
    "4": "16px",
    "6": "24px",
    "8": "32px",
  },
} as const;

export type DesignTokens = typeof tokens;
export type ColorToken = keyof typeof tokens.color;
export type FontToken = keyof typeof tokens.font;
export type RadiusToken = keyof typeof tokens.radius;
export type SpaceToken = keyof typeof tokens.space;
