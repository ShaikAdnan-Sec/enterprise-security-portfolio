FROM mcr.microsoft.com/playwright:v1.66.0-noble

RUN useradd --uid 10001 --create-home tester
WORKDIR /browser
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY tsconfig.json playwright.config.ts ./
COPY tests tests
RUN mkdir -p out && chown -R tester /browser
USER 10001
CMD ["npx", "playwright", "test"]
