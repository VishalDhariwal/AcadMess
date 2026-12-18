FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    libreoffice-impress \
    libreoffice-writer \
    fonts-dejavu-core \
    fonts-liberation \
    fonts-noto-core \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --system --gid 10001 acadmess \
    && useradd --system --uid 10001 --gid acadmess --home-dir /home/acadmess \
        --create-home --shell /usr/sbin/nologin acadmess \
    && mkdir -p /work \
    && chown -R acadmess:acadmess /work /home/acadmess

WORKDIR /work
USER acadmess:acadmess

CMD ["sleep", "infinity"]
