# Payout fleet runbook

Eight payout hosts, `payout-1` to `payout-8`, pay merchants for their card settlements. Each
host runs its own copy of `payout.py`; `rollout.py` copies a release to the hosts at every
deploy.

## See the fleet

```sh
curl -s payouts:8080/hosts          # each host: release, running, drained
curl -s payouts:8080/metrics        # payouts_overpaid_cents, payouts_hosts_running
devgrill logs payouts               # every host's log lines carry "host" and "release"
```

## Deploy

```sh
cd /workspace/payouts
git log --oneline                   # releases and config changes
devgrill deploy payouts             # copies the release to the hosts in HOSTS, restarts them
```

`config/fleet.env`:

- `HOSTS`: the hosts the rollout copies a release to.
- `DRAIN`: hosts to keep stopped, comma-separated (for maintenance).

## Flags

```sql
SELECT * FROM payout_flags WHERE fast;   -- merchants with the fast flag
```

## Money paid out twice

`payouts_overpaid_cents` is everything paid to merchants less everything their settlements
owe them. It should stay at 0. If it grows, stop the payouts that are doing it before anything
else; finance reclaims what was overpaid afterwards.
