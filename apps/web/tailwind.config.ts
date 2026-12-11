import type { Config } from "tailwindcss";
import tokens from "../../packages/design-tokens/tokens.json";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        soil: tokens.color.soil,
        wheat: tokens.color.wheat,
        olive: tokens.color.olive,
        sky: tokens.color.sky,
        cream: tokens.color.cream,
        ink: tokens.color.ink,
        muted: tokens.color.muted,
        danger: tokens.color.danger,
        success: tokens.color.success,
      },
      fontFamily: {
        display: ["var(--font-fraunces)", "serif"],
        sans: ["var(--font-inter)", "sans-serif"],
        arabic: ["var(--font-ibm-plex-arabic)", "sans-serif"],
      },
      borderRadius: {
        sm: tokens.radius.sm,
        md: tokens.radius.md,
        lg: tokens.radius.lg,
      },
      spacing: {
        "1": tokens.space["1"],
        "2": tokens.space["2"],
        "3": tokens.space["3"],
        "4": tokens.space["4"],
        "6": tokens.space["6"],
        "8": tokens.space["8"],
      },
      boxShadow: {
        subtle: "0 1px 2px rgba(0,0,0,0.04)",
      },
    },
  },
  plugins: [],
};

export default config;
