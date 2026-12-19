import { clsx, type ClassValue } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

// Teach tailwind-merge the custom token names from app/theme.css, or it mistakes text-<role> for a colour.
const twMerge = extendTailwindMerge({
  extend: {
    theme: {
      spacing: ["control", "control-sm", "hit", "thumb", "gutter"],
      radius: ["pill", "box"],
      shadow: ["hairline", "hairline-strong", "overlay", "floating", "tray", "modal"],
      text: ["page-md", "wordmark", "title-lg", "title-md", "title-sm", "body-md", "body-sm", "label-lg", "label-md", "label-sm", "banner"],
    },
    classGroups: {
      z: [{ z: ["tray", "overlay", "modal"] }],
    },
  },
});

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
