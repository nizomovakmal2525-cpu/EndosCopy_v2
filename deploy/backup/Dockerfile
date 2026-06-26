FROM alpine:3.21

ARG MC_RELEASE=RELEASE.2025-05-21T01-59-54Z
RUN apk add --no-cache age ca-certificates postgresql16-client tar \
    && wget -q "https://dl.min.io/client/mc/release/linux-amd64/archive/mc.${MC_RELEASE}" -O /usr/local/bin/mc \
    && chmod +x /usr/local/bin/mc

WORKDIR /operations
ENTRYPOINT ["/bin/sh"]
