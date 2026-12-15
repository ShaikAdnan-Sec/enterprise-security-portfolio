FROM caddy:2.11.9

RUN addgroup -S -g 10001 gateway && adduser -S -D -H -u 10001 -G gateway gateway \
    && mkdir -p /data /config && chown -R 10001:10001 /data /config
COPY Caddyfile /etc/caddy/Caddyfile
USER 10001
EXPOSE 8443
