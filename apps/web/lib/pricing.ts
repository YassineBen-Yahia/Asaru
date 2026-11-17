import type { LibrarySound, SoundPrice } from "@/lib/api"

/**
 * The price a buyer sees for a sound: the creator's price plus Asaru's commission, rounded up to a whole
 * credit; free stays free. Same rule as the API (asaru/billing/pricing.py), used only to preview a price
 * before publishing: the API decides the real one.
 */
export function previewPrice(prix: number, rate: number): SoundPrice {
  if (prix <= 0) return { createur: 0, commission: 0, total: 0 }
  const total = Math.ceil(Number((prix * (1 + rate)).toFixed(6))) // toFixed: no 22.000000000000004
  return { createur: prix, commission: total - prix, total }
}

/**
 * A paying sound the account cannot buy: not its own, and `creditsSons` (the credits that may pay sounds, which
 * leave out the free sign-up credits) do not cover it. Only a hint, the API refuses the same way (402).
 */
export function isSoundLocked(sound: LibrarySound | undefined, creditsSons: number | undefined): boolean {
  if (!sound || creditsSons === undefined) return false
  return sound.prix_detail.total > 0 && !sound.est_a_moi && creditsSons < sound.prix_detail.total
}

/** "Gratuit", or the total in credits. */
export function priceLabel(price: SoundPrice): string {
  return price.total === 0 ? "Gratuit" : `${price.total.toLocaleString("fr-FR")} crédit${price.total > 1 ? "s" : ""}`
}
