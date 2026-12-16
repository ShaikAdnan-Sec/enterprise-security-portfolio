FROM mcr.microsoft.com/playwright:v1.66.0-noble

WORKDIR /agent
COPY package.json package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund
COPY *.ts ./
USER pwuser
CMD ["node", "run.ts"]
