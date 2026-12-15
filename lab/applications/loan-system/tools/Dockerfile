FROM python:3.14-slim-trixie AS runtime

RUN useradd --system --uid 10001 --create-home lms \
    && mkdir -p /secrets /pki \
    && chown 10001:10001 /secrets /pki \
    && chmod 700 /secrets
ENV FREETDSCONF=/app/freetds.conf
WORKDIR /app
COPY applications/loan-system/tools/freetds.conf .
COPY applications/loan-system/tools/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY population/names.yaml population/org-model.yaml population/generate.py population/
COPY applications/loan-system/tools/lms_tools ./lms_tools
USER 10001

FROM runtime AS tests

USER root
COPY applications/loan-system/tools/requirements-test.txt .
RUN pip install --no-cache-dir -r requirements-test.txt
COPY applications/loan-system/tools/tests ./tests
COPY applications/loan-system/fixtures ./fixtures
COPY applications/loan-system/e2e ./e2e
USER 10001
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-m", "not ratelimit and not bureaudown", "e2e"]
