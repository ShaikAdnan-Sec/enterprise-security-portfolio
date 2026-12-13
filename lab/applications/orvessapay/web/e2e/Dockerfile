FROM mcr.microsoft.com/playwright:v1.66.0-noble

WORKDIR /e2e
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY tsconfig.json playwright.config.ts ./
COPY tests tests
RUN chown -R pwuser /e2e
USER pwuser
CMD ["npx", "playwright", "test"]
