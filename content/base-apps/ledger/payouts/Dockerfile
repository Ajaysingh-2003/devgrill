# The payout fleet: eight payout hosts (processes) and the supervisor that runs them (fleet.py).
# Every host starts with the image's release, which is also what a host rebuilt from the image
# gets back (/opt/fleet/image).
FROM python:3.14-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN pip install --quiet "psycopg[binary]==3.3.6" "prometheus-client==0.26.0"
COPY fleet.py /opt/fleet/fleet.py
COPY payout.py rollout.py RUNBOOK.md /srv/payouts/
COPY config /srv/payouts/config
RUN mkdir -p /opt/fleet/image \
    && cp /srv/payouts/payout.py /opt/fleet/image/ \
    && for n in 1 2 3 4 5 6 7 8; do \
         mkdir -p /srv/hosts/payout-$n && cp /srv/payouts/payout.py /srv/hosts/payout-$n/; \
       done
WORKDIR /srv/payouts
EXPOSE 8080 8081
CMD ["python3", "/opt/fleet/fleet.py"]
