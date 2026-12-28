FROM python:3.14-slim-trixie

RUN useradd --system --uid 10001 loader && mkdir -p /data /secrets && chown loader /data /secrets
WORKDIR /lab
COPY applications/orvessapay/loader/requirements.txt applications/orvessapay/loader/requirements.txt
RUN pip install --no-cache-dir -r applications/orvessapay/loader/requirements.txt pyyaml==6.0.3
COPY population/names.yaml population/org-model.yaml population/generate.py population/
COPY customers/generate.py customers/model.yaml customers/
COPY applications/orvessapay/loader/load.py applications/orvessapay/loader/help-articles.yaml applications/orvessapay/loader/
USER 10001

CMD ["sh", "-c", "python customers/generate.py --scale \"${DATA_SCALE:-small}\" --out /data --summary /data/SUMMARY.md && python population/generate.py --out /data/workforce --summary /data/workforce/SUMMARY.md && python applications/orvessapay/loader/load.py --data /data --workforce /data/workforce --secrets /secrets"]
