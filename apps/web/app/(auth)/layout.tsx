import { Logo } from "@/components/brand/logo"

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <main className="flex min-h-svh flex-col items-center justify-center gap-8 px-6 py-12">
      <Logo className="h-6" />
      <div className="w-full max-w-sm">{children}</div>
    </main>
  )
}
