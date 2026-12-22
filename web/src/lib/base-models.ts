/** Base models a LoRA can target, for links that don't say (Hugging Face, direct). */
export const BASE_MODELS = ["Krea 2", "MOSS Image", "Qwen Image", "Z-Image", "Wan 2.2", "LTX 2.5", "MiniMax H3", "Flux Klein", "Ideogram", "Ming Image", "Boogu", "Other"];

const LOGOS: [RegExp, string][] = [
  [/minimax|h3/i, "minimax"],
  [/qwen/i, "qwen"],
  [/z-?image/i, "zimage"],
  [/krea/i, "krea"],
  [/boogu/i, "boogu"],
  [/moss/i, "moss"],
  [/ideogram/i, "ideogram"],
  [/ming[- ]?image/i, "ming"],
  [/flux/i, "flux"],
  [/wan/i, "wan"],
  [/ltx/i, "ltx"],
];

/** The logo file (public/<name>.webp) for a base model name; the HearmemanAI mark when none matches. */
export function logoFor(baseModel: string): string {
  return LOGOS.find(([re]) => re.test(baseModel))?.[1] ?? "hm";
}
