FROM python:3.14-slim-trixie AS runtime

RUN useradd --system --uid 10001 --create-home cardsim \
    && mkdir -p /secrets && chown 10001:10001 /secrets && chmod 700 /secrets
WORKDIR /app
COPY applications/payment-switch/simulators/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY population/names.yaml data/names.yaml
COPY customers/model.yaml data/customers-model.yaml
COPY applications/payment-switch/simulators/cardsim ./cardsim
USER 10001

FROM runtime AS tests

USER root
COPY applications/payment-switch/simulators/requirements-test.txt .
RUN pip install --no-cache-dir -r requirements-test.txt
COPY applications/payment-switch/tests ./tests
USER 10001
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-m", "not standin", "tests"]
