FROM python:3.14-slim-trixie AS runtime

RUN useradd --system --uid 10001 --create-home settlement \
    && mkdir -p /secrets /realm /data && chown 10001:10001 /secrets /realm /data && chmod 700 /secrets
ENV FREETDSCONF=/app/freetds.conf
WORKDIR /app
COPY applications/settlement/tools/freetds.conf applications/settlement/tools/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY population/names.yaml population/org-model.yaml population/generate.py population/
COPY applications/settlement/tools/settlement_tools ./settlement_tools
USER 10001

FROM runtime AS tests

USER root
COPY applications/settlement/tools/requirements-test.txt .
RUN pip install --no-cache-dir -r requirements-test.txt
COPY applications/settlement/e2e ./e2e
USER 10001
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-m", "not bankdown", "e2e"]
