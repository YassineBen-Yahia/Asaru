import { cn } from "@/lib/utils"
import { LOGO_VIEWBOX, MARK_PATH, SYMBOL_VIEWBOX, WORDMARK_PATH } from "@/components/brand/logo-paths"

// Brand rules (Asaru logo files/README.txt): mark in teal (light teal on dark), wordmark in ink
// (paper on dark); never recolour outside these, no shadow. Tokens resolve to exactly these colours.

/** `tone="paper"`: the dark-ground version (light teal mark, paper wordmark) whatever the theme, for the ink stage. */
export function Logo({ className, tone = "theme" }: { className?: string; tone?: "theme" | "paper" }) {
  return (
    <svg viewBox={LOGO_VIEWBOX} role="img" aria-label="Asaru" className={cn("h-5 w-auto", className)}>
      <path className={tone === "paper" ? "fill-[#5FA8A0]" : "fill-primary"} d={MARK_PATH} />
      <path className={tone === "paper" ? "fill-[#F4F0E8]" : "fill-foreground"} d={WORDMARK_PATH} />
    </svg>
  )
}

export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox={SYMBOL_VIEWBOX} aria-hidden className={cn("h-5 w-auto", className)}>
      <path className="fill-primary" d={MARK_PATH} />
    </svg>
  )
}
