FROM node:26-trixie-slim AS build
WORKDIR /web
COPY package.json package-lock.json ./
COPY merchant-dashboard/package.json merchant-dashboard/
COPY back-office/package.json back-office/
RUN npm ci --no-audit --no-fund
COPY . .
ARG APP
RUN npm run build --workspace "@orvessapay/${APP}"

FROM node:26-trixie-slim
ARG APP
ENV NODE_ENV=production
WORKDIR /web
COPY package.json package-lock.json ./
COPY merchant-dashboard/package.json merchant-dashboard/
COPY back-office/package.json back-office/
RUN npm ci --omit=dev --no-audit --no-fund --workspace "@orvessapay/${APP}" && npm cache clean --force
COPY common common
COPY ${APP}/server ${APP}/server
COPY --from=build /web/${APP}/dist ${APP}/dist
USER node
WORKDIR /web/${APP}
EXPOSE 3000
CMD ["node", "server/index.ts"]
