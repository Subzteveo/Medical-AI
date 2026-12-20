# Share Medical AI with a link

**Status: an existing Render deployment is recorded; release and hosting approval are not established by this guide.** As checked on 21 December 2026, the connected Render workspace reported one Singapore-hosted Medical AI service as not suspended, with its last deployment marked live at commit `61a7185484e06434c71ea12f2d2e9fb6f85ce58a` (19 December 2026); a separate Medical AI service was user-suspended. Automatic code deployment was off. This is a Render control-plane observation, **not** an independent browser sign-in test, evidence of hosting/privacy authorisation, or approval to invite users. The owner must reconcile those decisions and the existing deployment before proceeding. The pilot and public release gates remain **NO-GO**. The steps below describe a possible owner-authorised setup or change, not an approved release. The app is for research and learning only and gives no personal medical advice.
Its medical-device classification and any exemption remain unresolved.

**Hosting gate:** the Blueprint places the application and its session and trace
databases in Singapore, outside the recorded Australian application/storage hosting
boundary. Before creating or deploying it, obtain and record a revised hosting and
privacy decision explicitly approving this departure, including overseas processing
and access. See the [pilot operating boundary](PILOT_OPERATING_BOUNDARY_AND_REVIEW_BRIEF.md).
That decision alone does not change the NO-GO release status or authorize a pilot.

This guide is for the owner. The people you invite only need the link and their code.

## What your friends and family do

1. Open the link you send them (it ends in `.onrender.com`).
2. Paste the invitation code you gave them, and press sign in.
3. Ask a research or learning question. Every answer shows its sources and the use
   notice, and many answers are held back on purpose.

Nothing to install, no account, no developer tools. If nobody has used the app for 15
minutes it is asleep, and the first visit takes about a minute to wake it.

## What it costs and who can get in

- **Hosting:** Render's free plan, $0. The always-awake plan is US$7 a month, and you
  can switch later in Render.
- **No AI bills:** the app calls no paid AI service. It reads PubMed and
  ClinicalTrials.gov, which are free. A leaked link cannot run up a bill on the free plan.
- **Who can get in:** only someone with a code. You can see the sign-in page at the link,
  but nothing else opens without a code, and each code can be revoked.
- **Limits:** 10 sign-in attempts a minute per address and 30 searches a minute per
  person.

## One-time setup (about 15 minutes)

1. **Make the invitation codes.** In your Codespace (the "Open in GitHub Codespaces"
   button in the README), open a new terminal and run, once per person:

   ```bash
   medical-ai-admin invite --allowlist /tmp/friends.json --participant-id mum --credential-id mum-1 --ttl-days 30
   ```

   Each run prints one code, once. Write it down for that person. Use a nickname as the
   participant id, never a full name. When you have made them all, run
   `cat /tmp/friends.json` and copy everything it prints. That file holds only scrambled
   digests of the codes, not the codes themselves.

2. **Open a Render account** at render.com, signing in with your GitHub account.

3. **After the hosting/privacy and applicable release gates are satisfied, create the
   app from this repository.** In Render choose **New**, then **Blueprint**,
   pick `Subzteveo/Medical-AI`, and branch `main`. Render reads `render.yaml`, makes its own
   random secrets, and asks for `MEDICAL_AI_PILOT_ACCESS_JSON`: paste what you copied in
   step 1. Press **Deploy Blueprint**. The first build takes a few minutes.

4. **Disable Blueprint Auto Sync** in the Blueprint's settings as soon as the Blueprint
   is created. This is separate from the service's disabled code auto-deploy setting.
   Do not merge or sync Blueprint changes until Auto Sync is disabled; otherwise a
   `render.yaml` change can trigger a deploy without Manual Deploy.

5. **Check it.** Open `https://YOUR-APP.onrender.com/health/ready` in a browser; it should
   say `"status":"ready"`. Then open the main link and sign in with one of your codes.

6. **Send each person** the link and their own code, in separate messages. Never put a
   code inside the link.

## Later

- **Before every addition or removal:** copy the current `MEDICAL_AI_PILOT_ACCESS_JSON`
  value from **Environment** in Render into `/tmp/friends.json`, replacing any local
  copy. Protect the file as a secret. Do not edit an absent or stale copy: it can remove
  existing invitees or restore revoked credentials. Do not make concurrent edits.
- **Add someone:** run the invite command again with the freshly copied
  `/tmp/friends.json`, copy the file, and paste it over `MEDICAL_AI_PILOT_ACCESS_JSON`
  under **Environment** in Render. Render restarts the app, and everyone signs in again
  with their same code.
- **Remove someone:** run
  `medical-ai-admin revoke --allowlist /tmp/friends.json --participant-id mum` on the
  freshly copied file, then paste it into Render the same way.
- **Update the app:** after you merge a change into `main`, press **Manual Deploy** in
  Render. Keep Blueprint Auto Sync disabled; environment changes can still restart the
  app when you save them.
- **Take it offline:** **Suspend** the service in Render, or delete it.

## What a restart loses

The free plan keeps no files. Each restart, redeploy or 15-minute sleep clears sign-in
sessions and the record numbers of past searches, so people sign in again with the same
code and old record numbers stop opening. The invitation list is kept, because it lives
in the Render setting.

## What to tell people

- It is for research and learning only, and it does not diagnose or recommend treatment.
- Never type their own or anyone else's name, symptoms story, Medicare number or other
  personal details.
- A held-back answer is normal. Read the sources it lists.

See [TESTER_GUIDE.md](TESTER_GUIDE.md) for the longer version.

## Checks still unverified

A Render deployment exists, but the evidence recorded in this guide does **not** establish end-to-end invitation login, deployed database writeability, how Render forwards visitor addresses for sign-in rate limiting, or cold-start/wake-up behaviour. Render's `live` deployment status is not a substitute for those checks. Do not invite testers, expand access, or represent the service as released without the applicable approvals and acceptance evidence.
