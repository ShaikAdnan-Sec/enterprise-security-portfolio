FROM caddy:2.11.9

RUN addgroup -S -g 10003 gateway && adduser -S -D -H -u 10003 -G gateway gateway \
    && mkdir -p /data /config && chown -R 10003:10003 /data /config
COPY Caddyfile /etc/caddy/Caddyfile
USER 10003
EXPOSE 8443 9443
