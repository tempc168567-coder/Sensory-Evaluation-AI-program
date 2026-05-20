# Custom PostgreSQL 15 image with MinIO client for WAL archiving.
#
# Enable WAL archiving by switching the `db` service in docker-compose.prod.yml
# to use this image and adding the -c flags shown in the comments below.
#
# Build:
#   docker build -t sensory-postgres docker/postgres/
#
# docker-compose.prod.yml snippet:
#   db:
#     build:
#       context: .
#       dockerfile: docker/postgres/Dockerfile
#     command: >
#       postgres
#         -c wal_level=replica
#         -c archive_mode=on
#         -c "archive_command=/archive.sh %p %f"
#         -c max_wal_senders=3
#         -c wal_keep_size=256
FROM postgres:15-alpine

RUN apk add --no-cache bash curl && \
    ARCH=$(uname -m | sed 's/x86_64/amd64/;s/aarch64/arm64/') && \
    curl -sSfL \
      "https://dl.min.io/client/mc/release/linux-musl-${ARCH}/mc" \
      -o /usr/local/bin/mc && \
    chmod +x /usr/local/bin/mc

COPY docker/postgres/archive.sh /archive.sh
RUN chmod +x /archive.sh
