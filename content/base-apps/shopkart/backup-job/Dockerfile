# ShopKart's backup job host. It has the Postgres 17 and 18 clients side by side, as a fleet
# half way through an upgrade does, and no Postgres data folder of its own. Optional (scenario
# `services:`). The apk repositories are read over http: packages are signed, and the office
# proxy re-signs TLS.
FROM postgres:18-alpine
RUN sed -i 's/https:/http:/' /etc/apk/repositories \
    && apk add --no-cache python3 postgresql17-client
ENV PYTHONUNBUFFERED=1
WORKDIR /srv/backups
COPY job.py ./
COPY config ./config
ENTRYPOINT []
CMD ["python3", "job.py"]
