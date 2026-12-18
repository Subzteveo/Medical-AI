# Share Medical AI with a link

**Status: proposed. Nothing described here has been set up or put online.** Following
these steps puts a copy of the app on the internet behind invitation codes. Doing that is
an owner decision, and this project's own records still list pilot and public release as
NO-GO; record the decision before step 3. The app is for research and learning only. It
is not a medical device and gives no personal medical advice.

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

3. **Create the app from this repository.** In Render choose **New**, then **Blueprint**,
   pick `Subzteveo/Medical-AI`, and branch `main`. Render reads `render.yaml`, makes its own
   random secrets, and asks for `MEDICAL_AI_PILOT_ACCESS_JSON`: paste what you copied in
   step 1. Press **Deploy Blueprint**. The first build takes a few minutes.

4. **Check it.** Open `https://YOUR-APP.onrender.com/health/ready` in a browser; it should
   say `"status":"ready"`. Then open the main link and sign in with one of your codes.

5. **Send each person** the link and their own code, in separate messages. Never put a
   code inside the link.

## Later

- **Add someone:** run the invite command again with the same `/tmp/friends.json` (or a
  fresh copy of the current list from Render), copy the file, and paste it over
  `MEDICAL_AI_PILOT_ACCESS_JSON` under **Environment** in Render. Render restarts the
  app, and everyone signs in again with their same code.
- **Remove someone:** run
  `medical-ai-admin revoke --allowlist /tmp/friends.json --participant-id mum` on the same
  file, then paste it into Render the same way.
- **Update the app:** after you merge a change into `main`, press **Manual Deploy** in
  Render. Nothing updates by itself.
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

## Not yet tried

This setup has not been run on Render. These are unproven until the first deploy: that
Render runs the image as its built-in user so the app can write its two database files,
how Render passes visitor addresses to the sign-in limit, and the wake-up time.
