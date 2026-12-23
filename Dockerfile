FROM python:3.11-slim AS builder

ARG INSTALL_DEEP=false

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_SYSTEM_PYTHON=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv

COPY pyproject.toml README.md alembic.ini ./
COPY src ./src
COPY alembic ./alembic

RUN if [ "$INSTALL_DEEP" = "true" ]; then \
      uv pip install --no-cache --torch-backend cpu ".[deep]"; \
    else \
      uv pip install --no-cache --torch-backend cpu .; \
    fi

FROM python:3.11-slim AS runtime

ARG INSTALL_LIBREOFFICE=false

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/home/acadmess \
    TMPDIR=/tmp

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    && if [ "$INSTALL_LIBREOFFICE" = "true" ]; then \
      apt-get install -y --no-install-recommends \
        libreoffice-impress \
        libreoffice-writer \
        libreoffice-common \
        fonts-dejavu-core; \
    fi \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin/acadmess /usr/local/bin/acadmess
COPY --from=builder /usr/local/bin/alembic /usr/local/bin/alembic
COPY pyproject.toml README.md alembic.ini ./
COPY src ./src
COPY alembic ./alembic

# RapidOCR downloads detector/recognizer weights beside its installed package when deep extraction is enabled.
RUN mkdir -p /usr/local/lib/python3.11/site-packages/rapidocr/models \
    && chown -R 10001:10001 /usr/local/lib/python3.11/site-packages/rapidocr \
    && chmod -R a+rwX /usr/local/lib/python3.11/site-packages/rapidocr/models

RUN groupadd --system --gid 10001 acadmess \
    && useradd --system --uid 10001 --gid acadmess --home-dir /home/acadmess \
        --create-home --shell /usr/sbin/nologin acadmess \
    && mkdir -p /app/data/storage /app/data/render_tmp /app/data/hf_cache \
    && chown -R acadmess:acadmess /app/data /home/acadmess

USER acadmess:acadmess

EXPOSE 8080

CMD ["sh", "-c", "alembic upgrade head && exec acadmess api serve --host 0.0.0.0 --port 8080"]
