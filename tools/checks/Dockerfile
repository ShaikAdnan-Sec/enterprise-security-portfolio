FROM ubuntu:24.04

ARG TERRAFORM_VERSION=1.17.3
ARG PACKER_VERSION=1.16.3
ARG TFLINT_VERSION=0.66.0
ARG GITLEAKS_VERSION=8.24.3
ARG LYCHEE_VERSION=0.24.2
ARG CHECKOV_VERSION=3.4.14
ARG ACTIONS_LOCK_VERSION=0.5.1
ARG ACTIONS_LOCK_SHA256=94009f287cfcc046ff371824824c203a8a44c981ca2dac344052744897c29c3a

RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl git jq python3 python3-venv shellcheck unzip \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home checks \
    && mkdir /cache && chown checks /cache

RUN set -eu; cd /tmp; \
    fetch() { curl -fsSL --retry 5 -O "$1"; }; \
    for tool in "terraform ${TERRAFORM_VERSION}" "packer ${PACKER_VERSION}"; do \
        set -- $tool; base="https://releases.hashicorp.com/$1/$2"; \
        fetch "$base/$1_$2_linux_amd64.zip"; fetch "$base/$1_$2_SHA256SUMS"; \
        sha256sum --check --ignore-missing --status "$1_$2_SHA256SUMS"; unzip -qo "$1_$2_linux_amd64.zip" "$1" -d /usr/local/bin; \
    done; \
    fetch "https://github.com/terraform-linters/tflint/releases/download/v${TFLINT_VERSION}/tflint_linux_amd64.zip"; \
    fetch "https://github.com/terraform-linters/tflint/releases/download/v${TFLINT_VERSION}/checksums.txt"; \
    sha256sum --check --ignore-missing --status checksums.txt; unzip -qo tflint_linux_amd64.zip -d /usr/local/bin; \
    fetch "https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSION}/gitleaks_${GITLEAKS_VERSION}_linux_x64.tar.gz"; \
    fetch "https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSION}/gitleaks_${GITLEAKS_VERSION}_checksums.txt"; \
    sha256sum --check --ignore-missing --status "gitleaks_${GITLEAKS_VERSION}_checksums.txt"; \
    tar -xzf "gitleaks_${GITLEAKS_VERSION}_linux_x64.tar.gz" -C /usr/local/bin gitleaks; \
    lychee="lychee-x86_64-unknown-linux-gnu.tar.gz"; base="https://github.com/lycheeverse/lychee/releases/download/lychee-v${LYCHEE_VERSION}"; \
    fetch "$base/$lychee"; fetch "$base/$lychee.sha256"; sha256sum --check --status "$lychee.sha256"; mkdir lychee; tar -xzf "$lychee" -C lychee; \
    install "$(find lychee -type f -name lychee)" /usr/local/bin/lychee; \
    curl -fsSL --retry 5 -o actions-lock "https://github.com/github/gh-actions-lock/releases/download/v${ACTIONS_LOCK_VERSION}/linux-amd64"; \
    echo "${ACTIONS_LOCK_SHA256}  actions-lock" | sha256sum --check --status; install actions-lock /usr/local/bin/actions-lock; \
    rm -rf /tmp/*

RUN python3 -m venv /opt/python && python3 -m venv /opt/checkov \
    && /opt/python/bin/pip install --no-cache-dir "boto3==1.45.1" "cryptography==51.0.1" "pytest==9.2.0" "PyYAML==6.0.5" "zensical==0.1.7" \
    && /opt/checkov/bin/pip install --no-cache-dir "checkov==${CHECKOV_VERSION}" \
    && ln -s /opt/checkov/bin/checkov /usr/local/bin/checkov

COPY checks.sh /usr/local/bin/checks
RUN chmod 755 /usr/local/bin/checks

ENV PATH=/opt/python/bin:/usr/local/bin:/usr/bin:/bin
USER checks
ENTRYPOINT ["checks"]
