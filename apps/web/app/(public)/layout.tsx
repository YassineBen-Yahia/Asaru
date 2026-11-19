/** The pages anyone can open: no account, no sidebar, nothing private is ever requested from here. */
export default function PublicLayout({ children }: { children: React.ReactNode }) {
  return <div className="flex min-h-svh flex-col">{children}</div>
}
