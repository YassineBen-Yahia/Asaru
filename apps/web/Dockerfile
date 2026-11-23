# Interface Asaru (Next.js). Construire depuis la racine du dépôt : docker compose build web
# L'adresse de l'API est figée dans le code client au moment du build (NEXT_PUBLIC_API_URL) : c'est l'adresse
# que le NAVIGATEUR utilise pour joindre l'API, pas celle du réseau interne de Docker.
FROM node:24-slim AS build
RUN corepack enable && corepack prepare pnpm@12.21.0 --activate
WORKDIR /app
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY . .
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL NEXT_TELEMETRY_DISABLED=1
RUN pnpm build

FROM node:24-slim
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1
COPY --from=build /app ./
EXPOSE 3000
# Next.js lancé directement : pas de pnpm au démarrage (corepack le retéléchargerait à chaque lancement).
CMD ["node", "node_modules/next/dist/bin/next", "start", "--hostname", "0.0.0.0", "--port", "3000"]
