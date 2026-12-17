# Deploying the Medical AI evidence workbench (proposed)

**Status: proposed operator guide (chunk C7). Using it to expose the service on the
internet, or to invite anyone, is not authorised until the owner records a deployment
decision.** It describes how the pieces fit; it is not evidence that any host has been
set up, and nothing in this repository has been deployed. The tool is for research and
learning only; it is not a medical device and gives no patient-specific advice.

For a single person on their own computer, use `medical-ai-try` instead (see the
top-level README). This guide is for a server that other invited people reach over
HTTPS.

## What runs

| Piece | File | Role |
|---|---|---|
| `app` | `docker-compose.yml`, `../Dockerfile` | The API and web page, non-root (uid 10001), read-only filesystem, no host port. |
| `caddy` | `docker-compose.yml`, `Caddyfile` | HTTPS edge: obtains and renews the certificate, publishes ports 80 and 443, forwards to `app:8000`. |
| systemd unit | `medical-ai.service` | Starts and stops both with `docker compose` at boot. |

Caddy overwrites `X-Forwarded-For` with the connecting address and sets a fresh
`X-Request-ID`, so the app must run with `MEDICAL_AI_TRUSTED_PROXY_COUNT=1`. Request
bodies (which hold questions) are capped at 64 KB and never logged; `Cookie`,
`Authorization`, `Proxy-Authorization` and the request id are removed from Caddy's
access log. HSTS is sent on every response.

## Host prerequisites

- A Linux host with Docker Engine and the Docker Compose plugin (`docker compose`).
- A DNS name (A and/or AAAA record) that points at the host.
- Inbound TCP 80 and 443 (and UDP 443 for HTTP/3) open to the internet, for
  certificate issuance and HTTPS. Nothing else needs to be open.
- Outbound HTTPS to the certificate authority, `eutils.ncbi.nlm.nih.gov` and
  `clinicaltrials.gov`.
- This repository checked out at `/opt/medical-ai` at the reviewed commit.

## Environment file custody

All configuration and secrets live in one file outside the repository:

```bash
sudo install -d -o root -g root -m 0700 /etc/medical-ai
sudo install -o root -g root -m 0600 /opt/medical-ai/deploy/medical-ai.env.example /etc/medical-ai/medical-ai.env
sudo editor /etc/medical-ai/medical-ai.env
```

Keep it `root:root`, mode `0600`. Generate each secret on the host (for example
`openssl rand -base64 48`) and paste it in; never copy a filled-in file into the
repository, an issue, a pull request, a chat or CI. Set at least:

- `MEDICAL_AI_TRACE_HMAC_KEY` and `MEDICAL_AI_PILOT_SESSION_SECRET` (32 bytes or more each);
- `MEDICAL_AI_DOMAIN` and `MEDICAL_AI_ACME_EMAIL` (every `docker compose` command, for the app too, refuses to run without them, so each command below passes `--env-file`);
- `MEDICAL_AI_TRUSTED_PROXY_COUNT=1` and `MEDICAL_AI_PILOT_COOKIE_SECURE=true` (the example's values).

## First start

```bash
cd /opt/medical-ai
sudo docker compose --env-file /etc/medical-ai/medical-ai.env -f deploy/docker-compose.yml config --quiet
sudo docker compose --env-file /etc/medical-ai/medical-ai.env -f deploy/docker-compose.yml build app
sudo cp deploy/medical-ai.service /etc/systemd/system/medical-ai.service
sudo systemctl daemon-reload
sudo systemctl enable --now medical-ai
curl -fsS https://YOUR-DOMAIN/health
curl -fsS https://YOUR-DOMAIN/health/ready
```

`/health/ready` reports `not_ready` until the allowlist file exists (next step).

## Issuing an invitation

Invitations are a separate owner decision. When one is approved, run the admin tool
inside the app container; it prints the code once on standard output and stores only
its digest:

```bash
sudo docker compose --env-file /etc/medical-ai/medical-ai.env \
  -f /opt/medical-ai/deploy/docker-compose.yml exec app \
  medical-ai-admin invite --allowlist /var/lib/medical-ai/pilot_access.json \
  --participant-id tester-01 --credential-id tester-01-c1 --ttl-days 14
```

Give the code to the person directly, never in a link. `medical-ai-admin revoke`,
`rotate`, `list` and `check` take the same `--allowlist`; changes apply without a
restart.

## Logs

- Start and stop of the unit: `journalctl -u medical-ai`.
- App structured logs (no questions, tokens or cookies):
  `sudo docker compose --env-file /etc/medical-ai/medical-ai.env -f /opt/medical-ai/deploy/docker-compose.yml logs app`.
- Caddy access and certificate logs: the same command with `logs caddy`.

## Stopping and rolling back

- Stop everything: `sudo systemctl stop medical-ai`.
- Withdraw one person: `medical-ai-admin revoke` as above.
- Roll back: check out the previous reviewed commit in `/opt/medical-ai`, rebuild the
  `app` image, then `sudo systemctl restart medical-ai`.

## Not covered yet

Backups and trace retention (C14), a live-source smoke run (C15), accessibility
automation (C13), penetration testing, durable session revocation across restarts
and any clinical or regulatory approval. A host set up from this guide has not been
security-reviewed.
