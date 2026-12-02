FROM eceasy/cli-proxy-api:v8.1.11@sha256:17eeaa3cd165f5ea7898b5e0b9fefd63a3c6ee4eaa9d6b1b49a3dbf8adfc0c39

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 python3-yaml \
    && rm -rf /var/lib/apt/lists/*
COPY docker/bootstrap.py /usr/local/lib/cliproxy/bootstrap.py

ENV PORT=8317
ENTRYPOINT ["python3", "/usr/local/lib/cliproxy/bootstrap.py"]
CMD []
