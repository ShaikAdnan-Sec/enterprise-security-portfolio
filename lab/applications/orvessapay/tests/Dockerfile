FROM python:3.15-slim-trixie

RUN useradd --system --uid 10001 tester
WORKDIR /tests
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
USER 10001

CMD ["python", "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider", "."]
