# apps/web

Interface Asaru (Next.js 16, App Router, shadcn/ui sur Radix, Tailwind v4, TanStack Query). Elle appelle l'API FastAPI de `apps/api`.

```bash
pnpm install
pnpm dev        # http://localhost:3000 (l'API doit tourner sur http://localhost:8000)
pnpm typecheck
pnpm lint
```

L'URL de l'API se règle avec `NEXT_PUBLIC_API_URL` (voir `.env.example`). Voir le README à la racine pour l'ensemble.
