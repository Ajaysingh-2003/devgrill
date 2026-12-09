# The company's shared services, outside the player's repos: off-site storage for backups, a
# restore test, the mail relay and the pager. Optional (scenario `services:`).
#
# It holds a small scratch Postgres for restore tests, initialised at build time. Restores run
# as a role that is not a superuser and never through psql, so a backup file can't run commands.
# The apk repositories are read over http: packages are signed, and the office proxy re-signs TLS.
FROM postgres:18-alpine
RUN sed -i 's/https:/http:/' /etc/apk/repositories && apk add --no-cache python3 py3-psycopg
ENV PYTHONUNBUFFERED=1 SCRATCH=/srv/scratch STORE=/srv/store
WORKDIR /srv/ops
RUN install -d -o postgres -g postgres "$SCRATCH" "$STORE" /srv/ops
COPY server.py ./
USER postgres
RUN initdb -D "$SCRATCH" -U postgres -A trust --no-locale -E UTF8 > /dev/null \
    && printf '%s\n' "listen_addresses = ''" "unix_socket_directories = '/tmp'" "fsync = off" \
        "full_page_writes = off" "synchronous_commit = off" "shared_buffers = 32MB" \
        "maintenance_work_mem = 48MB" "max_wal_size = 256MB" "wal_level = minimal" \
        "max_wal_senders = 0" "autovacuum = off" "max_connections = 10" \
        >> "$SCRATCH/postgresql.conf" \
    && pg_ctl -D "$SCRATCH" -w start > /dev/null \
    && psql -h /tmp -U postgres -qc "CREATE ROLE shopkart LOGIN" -c "CREATE ROLE verifier" \
        -c "CREATE ROLE replicator" \
    && pg_ctl -D "$SCRATCH" -w stop > /dev/null
EXPOSE 8080 8081
ENTRYPOINT []
CMD ["python3", "server.py"]
