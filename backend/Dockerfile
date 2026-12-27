FROM python:3.14-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 RUNTIME_DIR=/srv/breastcare/runtime
WORKDIR /srv/breastcare
COPY requirements.txt .
RUN --mount=type=secret,id=breastcare_build_ca \
    if [ -s /run/secrets/breastcare_build_ca ]; then \
        cat /etc/ssl/certs/ca-certificates.crt /run/secrets/breastcare_build_ca > /tmp/breastcare-build-ca.pem; \
        export PIP_CERT=/tmp/breastcare-build-ca.pem; \
        trap 'rm -f /tmp/breastcare-build-ca.pem' EXIT; \
    fi; \
    pip install -r requirements.txt && useradd --create-home --uid 10001 breastcare
RUN mkdir -p /srv/breastcare/runtime && chown breastcare:breastcare /srv/breastcare/runtime
COPY alembic.ini .
COPY app app
COPY migrations migrations
COPY scripts scripts
USER breastcare
