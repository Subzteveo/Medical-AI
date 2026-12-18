# Operator runbook (proposed)

**Status: proposed. Every procedure below is unproven on a host.** Nothing in this
repository has been deployed, and none of these steps has been run against a real host,
container registry or certificate authority. Hosting, invitations, enabling timers,
creating secrets, penetration testing and release are not authorised: each is a separate
owner decision (`deploy/README.md`, `project_docs/RELEASE_AND_OPERATIONS.md`). This runbook
describes what an operator would do once the owner has made those decisions; it is not
evidence that the steps work.

The tool is for research and learning only. It is not a medical device and gives no
patient-specific advice. Public, pilot, commercial and clinical release remain NO-GO.

Evidence words used here are the repository's: `proposed`, `generated`, `inspected`,
`executed`, `passed`, `blocked`, `unproven`. Every row of the next table is `proposed`
and `unproven`; the column on the right says what would have to happen first.

| Procedure | State | What is missing before it counts as `executed` |
|---|---|---|
| Start and stop | proposed, unproven | A host with Docker, a DNS name, and the owner's deployment decision |
| Upgrade | proposed, unproven | A first deployment to upgrade; a registry or a recorded local image id |
| Roll back | proposed, unproven | An upgrade to roll back from; a trace database format check across versions |
| Rotate secrets | proposed, unproven | A running host; the owner's choice of who holds the secrets |
| Invitation lifecycle | proposed, unproven | The owner's invitation decision; a participant to invite |
| Incident handling | proposed, unproven | The owner's named contact and notification duties |
| Backup and restore drill | proposed, unproven | A host; a drill carried out and recorded |
| Allowlist copy | proposed, unproven | A decision on where copies are kept |

Conventions in the commands: `YOUR-DOMAIN` is the DNS name; the repository is checked out
at `/opt/medical-ai`; configuration and secrets are in `/etc/medical-ai/medical-ai.env`
(`root:root`, mode `0600`); state is in `/var/lib/medical-ai` (uid 10001, mode `0700`).
Every `docker compose` command passes `--env-file /etc/medical-ai/medical-ai.env`, because
compose refuses to run without `MEDICAL_AI_DOMAIN` and `MEDICAL_AI_ACME_EMAIL`.

## Start and stop

The unit `deploy/medical-ai.service` runs `docker compose up -d` for the app and the Caddy
edge, and `docker compose down` on stop. State lives on the host in `/var/lib/medical-ai`
and in the `caddy_data` and `caddy_config` volumes, so stopping does not delete it.

```bash
sudo systemctl start medical-ai
sudo systemctl status medical-ai
sudo systemctl stop medical-ai
```

Check that the app answers and is ready (the second call reports a boolean per
dependency and no paths, secrets or participant data):

```bash
curl -fsS https://YOUR-DOMAIN/health
curl -fsS https://YOUR-DOMAIN/health/ready
```

`not_ready` with `access_config: false` means the allowlist file does not exist yet or is
invalid; `trace_store: false` means the trace database file was refused (a symlink, a file
owned by another user, or one that is not a regular file).

What a restart resets. The app keeps sign-in and search rate-limit counters, and the state
that withholds a revoked influence source, in process memory only, so a restart clears
them. Browser sessions are stored in `pilot_sessions.sqlite3` and survive a restart.
Exactly one worker is supported (`MEDICAL_AI_WORKERS=1`); other values are refused.

Logs, which hold no questions, tokens or cookies:

```bash
sudo journalctl -u medical-ai
sudo docker compose --env-file /etc/medical-ai/medical-ai.env -f /opt/medical-ai/deploy/docker-compose.yml logs app
sudo docker compose --env-file /etc/medical-ai/medical-ai.env -f /opt/medical-ai/deploy/docker-compose.yml logs caddy
```

## Upgrade

The compose file builds the image on the host as `medical-ai:local`. There is no registry
and so no registry digest. The only identity this guide can record for an image is the
local image id, which is not a signed or portable digest. Moving to a registry with
pinned digests is an owner decision this runbook does not make.

1. Take a trace backup first (see "Backup and restore drill").
2. Record what is running, in the change log you keep outside the repository:

   ```bash
   git -C /opt/medical-ai rev-parse HEAD
   sudo docker image inspect --format '{{.Id}}' medical-ai:local
   ```

3. Keep the running image under a second name so that a roll back has something to start:

   ```bash
   sudo docker tag medical-ai:local medical-ai:previous
   ```

4. Move the checkout to the reviewed commit, check the compose file, rebuild, restart:

   ```bash
   sudo git -C /opt/medical-ai fetch origin
   sudo git -C /opt/medical-ai checkout --detach REVIEWED-COMMIT
   cd /opt/medical-ai
   sudo docker compose --env-file /etc/medical-ai/medical-ai.env -f deploy/docker-compose.yml config --quiet
   sudo docker compose --env-file /etc/medical-ai/medical-ai.env -f deploy/docker-compose.yml build app
   sudo systemctl restart medical-ai
   ```

5. Check `/health/ready`, sign in with a test invitation and run one search. Record the
   new commit and image id next to the old ones.

The reviewed commit is the one the owner named after reading the pull request and its
exact-head CI. A passing CI run is not a host check.

## Roll back

Roll back when step 5 of an upgrade fails or the owner asks.

1. Put the checkout back on the commit you recorded:

   ```bash
   sudo git -C /opt/medical-ai checkout --detach PREVIOUS-COMMIT
   ```

2. Start the kept image instead of rebuilding. Set `MEDICAL_AI_IMAGE_TAG=previous` in
   `/etc/medical-ai/medical-ai.env` (compose reads it for the image name), then:

   ```bash
   cd /opt/medical-ai
   sudo docker compose --env-file /etc/medical-ai/medical-ai.env -f deploy/docker-compose.yml config --quiet
   sudo systemctl restart medical-ai
   curl -fsS https://YOUR-DOMAIN/health/ready
   ```

3. Put the known-good image back under its usual name, then clear the override. Until you
   do, `medical-ai:local` is still the failed build, and the next upgrade copies it over
   `medical-ai:previous`, the only good image you have.

   ```bash
   sudo docker tag medical-ai:previous medical-ai:local
   ```

   Then delete the `MEDICAL_AI_IMAGE_TAG` line from `/etc/medical-ai/medical-ai.env` (or
   the next build will not be the image that starts), run `sudo systemctl restart medical-ai`
   and check `/health/ready` again.

Unproven: whether an older release can read a trace database that a newer release has
already changed (the newer release adds an `owner_digest` column in place). If the older
release will not start or `/health/ready` reports `trace_store: false`, restore the
backup from step 1 of the upgrade, using the same `MEDICAL_AI_TRACE_HMAC_KEY`.

## Rotate secrets

Generate each new value on the host, for example `openssl rand -base64 48`, and edit
`/etc/medical-ai/medical-ai.env`. Never paste a secret into an issue, a pull request, a
chat, a log or CI. After editing, `sudo systemctl restart medical-ai` so the container
reads the new file. A secret that has been exposed is an incident: see "Incident
handling".

| Secret | What changes when it changes |
|---|---|
| `MEDICAL_AI_PILOT_SESSION_SECRET` | Every browser session stops working; everyone signs in again with their invitation code. Invitation codes and the allowlist are unaffected. |
| `MEDICAL_AI_TRACE_HMAC_KEY` | The keyed query digests and trace owner digests computed from now on differ from the stored ones. Existing trace records can no longer be read by their owner and answer 404 to everyone. Keep the old key with any backup you may restore, because a restore needs the key that was in force when the records were made. Do not rotate this key casually. |
| `NCBI_API_KEY` | Replace it at NCBI first, then here. Searches to NCBI continue without a key at a lower rate. |
| An invitation code | Use `rotate` (next section). The environment file is not involved. |

The server refuses to start without the first two at 32 bytes or more.

## Invitation lifecycle

Each step needs the owner's decision first. Codes are printed once on standard output and
only their SHA-256 digest is stored in the allowlist file (`/var/lib/medical-ai/pilot_access.json`).
Give the code to the person directly, never in a link, and never record it in a log, a
ticket or a chat.

Issue (a participant id and a credential id are labels you choose; use ids that name no
real person):

```bash
sudo docker compose --env-file /etc/medical-ai/medical-ai.env \
  -f /opt/medical-ai/deploy/docker-compose.yml exec app \
  medical-ai-admin invite --allowlist /var/lib/medical-ai/pilot_access.json \
  --participant-id tester-01 --credential-id tester-01-c1 --ttl-days 14
```

Inspect (no tokens and no full digests are shown):

```bash
sudo docker compose --env-file /etc/medical-ai/medical-ai.env \
  -f /opt/medical-ai/deploy/docker-compose.yml exec app \
  medical-ai-admin list --allowlist /var/lib/medical-ai/pilot_access.json
sudo docker compose --env-file /etc/medical-ai/medical-ai.env \
  -f /opt/medical-ai/deploy/docker-compose.yml exec app \
  medical-ai-admin check --allowlist /var/lib/medical-ai/pilot_access.json
```

Replace a lost or exposed code (the old code stops working; the participant keeps their
participant id, and so keeps access to their own trace records):

```bash
sudo docker compose --env-file /etc/medical-ai/medical-ai.env \
  -f /opt/medical-ai/deploy/docker-compose.yml exec app \
  medical-ai-admin rotate --allowlist /var/lib/medical-ai/pilot_access.json \
  --participant-id tester-01 --credential-id tester-01-c2 --ttl-days 14
```

Withdraw someone:

```bash
sudo docker compose --env-file /etc/medical-ai/medical-ai.env \
  -f /opt/medical-ai/deploy/docker-compose.yml exec app \
  medical-ai-admin revoke --allowlist /var/lib/medical-ai/pilot_access.json \
  --participant-id tester-01
```

The allowlist is read again on every request, and an existing session is checked against
it each time, so a revocation, a rotation and an expiry should apply without a restart.
That is the design in `docs/PRIVACY_ARCHITECTURE.md`; it is unproven on a host. After a
revocation, `list` should show the participant as revoked; confirm the person can no
longer search.

An entry is never removed by a command: `revoke` marks it. An expired invitation stops
working at its expiry time without any action.

Never reuse a participant id, even after `revoke` or expiry. Trace records belong to the
participant id, so a different person who is later given an id that someone else used can
open that person's trace records (they hold no question wording, but they do show when
searches were made and how each ended). `invite` refuses a duplicate id; hand-editing the
allowlist file does not. Give every new person a new id.

## Incident handling

The owner names the person who decides, and the contact testers use, before the first
invitation. This runbook names neither and states no legal duty to notify anyone; whether
one applies is for the owner to establish.

Order of work for any incident:

1. **Contain.** Withdraw access (`revoke`), or stop the service (`sudo systemctl stop medical-ai`)
   if the cause is not understood.
2. **Preserve what you need, and no more.** Note times, request ids from the structured
   log (`X-Request-ID` appears in the log line) and which participant ids were involved.
   Do not copy questions, codes, cookies or secrets into notes.
3. **Tell the owner** what happened, what is contained and what is not known.
4. **Fix and record.** Record the cause and the change as a new evidence record; do not
   edit the earlier one.

| Incident | First action |
|---|---|
| An invitation code is exposed | `rotate` that participant, or `revoke` them. |
| A secret from the environment file is exposed | Rotate it (table above) and treat anything it protected as exposed until proven otherwise. |
| The environment file or the state directory was readable by someone else | Fix the owner and mode, then rotate every secret in the file. |
| Unexpected sign-ins or searches | `revoke` the participant ids concerned and read the Caddy and app logs for those times. |
| `/health/ready` reports `trace_store: false` | Stop; the trace database file was refused. Look at its owner, mode and whether it is a symlink. Do not delete it to make the page green. |
| The certificate cannot be renewed | Read the Caddy log; the edge needs outbound HTTPS to the certificate authority. |

### Accidental patient details

The pilot forbids entering patient details. A participant may do it anyway, and the
detector that tries to block it is heuristic: it can miss indirect identifiers.

What the code does with a question (from `docs/PILOT_DATA_INVENTORY.md`): the app does
not store the question or log it; the trace store keeps a keyed digest and statuses, not
the wording; Caddy does not log request bodies. Two copies can exist outside the app's
control: a question the detector did not block was sent to NCBI E-utilities or
ClinicalTrials.gov as search terms, and a result the participant downloaded holds their
search wording.

Steps:

1. Ask the participant to stop, to delete the downloaded file if they made one, and not
   to share it. Ask them for the time of the search and nothing else about the patient.
2. Do not put the wording, or anything that identifies the patient, in an issue, a pull
   request, a chat, a log or a ticket. Describe the incident by time, participant id and
   record id only.
3. Work out whether the wording left the app, by asking the participant what the page
   showed. A question the detector blocks gets the headline "This question is not
   supported here" and the line that the request appears to contain patient-specific or
   identifying health information and was not sent to public evidence connectors; then the
   wording did not reach a source. In any other case, or if you cannot tell, assume the
   wording was sent as search terms to NCBI E-utilities or ClinicalTrials.gov, and know
   that the app cannot recall it from those services. Trace records are readable only by
   the participant who made them, so the runbook gives the operator no way to look one up.
   Tell the owner what you found.
4. There is no command that deletes one trace record: `purge-traces` removes records by
   age only. The record holds no wording, so there is nothing to scrub in it, and the
   owner decides whether an earlier purge is warranted.
5. The owner decides about telling the participant, the patient or anyone else, and
   whether the pilot continues.

This runbook does not claim that patient details cannot get through. The Privacy
Architecture document says the same.

## Backup and restore drill

Only the trace database is backed up. Sessions and the allowlist are not (see "Allowlist
copy"). Run the drill on a scratch file, never over the live database, and record the
date, who ran it, how long it took and what happened. The drill is `proposed` and
`unproven` until someone has run it on a host and written that record.

Back up (a consistent copy while the app runs; the command refuses an existing `--out`,
and with no `--trace-db` it copies the database the app is using, even if the env file
overrides its path):

```bash
sudo docker compose --env-file /etc/medical-ai/medical-ai.env \
  -f /opt/medical-ai/deploy/docker-compose.yml exec -T app \
  medical-ai-admin backup \
  --out /var/lib/medical-ai/traces-backup-YYYYMMDD.sqlite3
```

Restore into a scratch path to prove the backup can be read, with the app left running:

```bash
sudo docker compose --env-file /etc/medical-ai/medical-ai.env \
  -f /opt/medical-ai/deploy/docker-compose.yml run --rm --no-deps -T \
  --entrypoint medical-ai-admin app restore \
  --backup /var/lib/medical-ai/traces-backup-YYYYMMDD.sqlite3 \
  --trace-db /var/lib/medical-ai/restore-drill.sqlite3
```

The restore command checks the backup before it writes, refuses an existing target and
checks its own output. Then delete the scratch file (`/var/lib/medical-ai/restore-drill.sqlite3`)
as root, and delete the drill's backup file if you do not want to keep it. Keep the key:
a restore is only readable by owners when `MEDICAL_AI_TRACE_HMAC_KEY` is the key the
records were made with; with another key, or from a backup made before owners were
recorded, the records answer 404 to everyone.

For a real restore the live file must be moved aside first (the target must not exist)
and the app stopped; the steps are in `deploy/README.md`. A backup file holds the same
records as the live database, so it is kept for as long as you keep the file: the 90-day
purge does not reach it. Moving backups off the host, encrypting them and deciding how
long to keep them are owner decisions this runbook does not make.

## Allowlist copy

The allowlist file holds each participant's id, credential id, the SHA-256 digest of
their code, expiry and a revoked flag. Copying it (to back it up, to move it to another
host or to set up a second environment) copies those flags as they were on that day.

**Putting an old copy back revives access that was withdrawn since.** Restoring a copy
made before a revocation makes the revoked participant valid again, and restoring one made
before a rotation makes the replaced code valid again, because the old digest returns.
Nothing in the app warns about this.

If a copy has to be restored:

1. Run `list` and `check` on the restored file before the app reads it.
2. Re-apply every `revoke` and `rotate` made since the copy was taken, from your change log.
3. Prefer issuing fresh invitations over restoring a copy.

Treat every copy like a secret: owner-only, kept with the access it describes, and deleted
when the pilot ends.

## What this runbook does not cover

Enabling the purge timer on a host (the units `deploy/medical-ai-purge.service` and
`deploy/medical-ai-purge.timer` are proposed and not enabled anywhere), scheduled or
off-host backups, encryption of backups, log retention and shipping, durable influence
revocation across restarts (that state is kept in process memory), accessibility testing
with real assistive technology, penetration testing, and any regulatory or clinical
approval. A host set up from these documents has
not been security-reviewed.
