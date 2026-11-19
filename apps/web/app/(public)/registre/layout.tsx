import { PublicHeader } from "@/components/app-shell/public-header"
import { SiteFooter } from "@/components/app-shell/site-footer"

export default function RegistryLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <PublicHeader />
      <main className="mx-auto w-full max-w-6xl flex-1 px-6 py-12">
        <div className="max-w-4xl">{children}</div>
      </main>
      <SiteFooter />
    </>
  )
}
