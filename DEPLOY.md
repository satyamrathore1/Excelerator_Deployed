# Deploying Excelerator for free

Excelerator can run in two ways from the same code:

| | Desktop exe | **Hosted** (this guide) |
|---|---|---|
| Who uses it | one person, on their PC | anyone you give the link + password |
| Needs gcloud installed | yes | **no** - it talks to Pub/Sub directly |
| Credentials live | on each PC | in the host's secrets |
| Results | saved to a folder | downloaded through the browser |

Hosted mode switches on with one setting, `EXCELERATOR_MODE = "hosted"`. Without
it, nothing changes for the desktop app.

---

## 1. Read this before you deploy anything

This tool can **publish production baseload messages** (`ingka-fms-ccsync-prod`)
and downloads cutover inventory data, using a Google service-account key. Hosting
it means that key sits in a third party's secret store and the data passes through
their servers.

- **Get your security / IT team's OK first.** That's a company decision, not
  something to settle from a free-tier signup page. If they say no to outside
  hosting, use **Option B** below - same code, but everything stays on your network.
- **Create a dedicated, least-privilege service account** for this - don't reuse a
  broad key. It needs only: *Pub/Sub Publisher* on `hcl_cutover_trigger_topic`, and
  *Pub/Sub Subscriber* on the five report subscriptions. Nothing else.
  Delete the key from the console the moment you suspect it leaked.
- **Two locks on the door.** The app refuses to start without a password, *and*
  Streamlit Community Cloud can restrict who can open the page at all (step 6).
- **Never commit the key.** The included `.gitignore` blocks `*.json` and
  `secrets.toml` - but it only protects `git`. If you upload files through
  GitHub's web page instead, it does *not* apply, so keep key files out of the folder.
- Community Cloud is a free community service with **no SLA and no support**.
  Fine for convenience; don't make it something a cutover can't proceed without.

---

## 2. Option A - Streamlit Community Cloud (free, no credit card)

**You need:** a free GitHub account, and the OK from section 1.

> Streamlit's free tier (checked against their docs when this was written -
> they say limits can change without notice): up to about 2 CPU cores and
> 2.7 GB RAM per app, 50 GB storage; an app with no visitors for 12 hours goes
> to sleep (anyone with access can wake it with one click); a free account gets
> **one private app**; apps deployed from a private repo are private, and you
> invite viewers by email.

### Step by step

1. **Make a service account and a key** (section 1), download the key `.json`.
   Keep it *outside* this folder.
2. **Generate the secrets block** on your PC (no installs needed beyond Python):
   ```
   python make_secrets_toml.py "C:\path\to\your-key.json"
   ```
   It prints a block starting `EXCELERATOR_MODE = "hosted"`, plus a randomly
   generated sign-in password (shown once - note it). Copy the whole block.
   Pass `--password "your own passphrase"` to choose the password instead.
3. **Create a PRIVATE GitHub repository** and put the contents of this folder in
   it, so `app.py` and `requirements.txt` sit at the top level of the repo.
   (It must be private: the code names your internal project, topic and
   subscriptions - and private repo is what gives you a private app.)
4. Go to **share.streamlit.io**, sign in with GitHub, choose **Create app** ->
   pick your repo, branch `main`, main file path `app.py`.
5. Open **Advanced settings**: set **Python 3.12**, paste the block from step 2
   into **Secrets**, then **Deploy**. The first build takes a few minutes.
6. **Restrict who can open it:** app menu -> **Settings -> Sharing** -> only
   specific people can view -> add your teammates' email addresses.
   Send them the password separately (not in the same message as the link).

### Safe first test

Don't start with a real trigger. Sign in, paste a **correlation ID from an earlier
run** and a store code, and click **Generate Reports**. That only *reads* from the
subscriptions - nothing is published. If the reports come back, credentials,
permissions and network are all fine. Only then try **Trigger Baseload**.

### What to expect

- **Keep the browser tab open during a run.** The wait for reports happens while
  your session is open. Close the tab (or let the laptop sleep) and polling stops.
- **A restart mid-run loses that run's files** (they live in temporary storage).
  Nothing is lost for good: the messages stay on the subscriptions, so paste the
  same correlation ID and click Generate Reports again.
- **Files are temporary.** Download what you need - there's a *Download
  everything (.zip)* button when a run finishes. Old runs are cleaned up after ~6 hours.
- To update the app, push to GitHub; it redeploys itself.

---

## 3. Option B - run it on a machine you already have (free, stays inside your network)

Use this if IT doesn't want credentials on an outside service, or you'd rather not
depend on one. Any always-on Windows or Linux PC/VM works.

```
pip install -r requirements.txt
python make_secrets_toml.py your-key.json > .streamlit\secrets.toml
streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

Teammates open `http://<that-machine's-name>:8501` and sign in with the password.

- Allow inbound TCP 8501 in that machine's firewall (company network only).
- Keep it running: a Windows scheduled task set to *run at startup*, or a service
  wrapper such as NSSM; on Linux, a systemd unit.
- Make `.streamlit\secrets.toml` readable only by the account that runs the app.
- Plain `http://` on a LAN sends the password unencrypted across the network. That's
  usually acceptable on a trusted office network; for anything wider, put it behind
  HTTPS (a reverse proxy such as Caddy or nginx).

---

## 4. Troubleshooting

| You see | Meaning / fix |
|---|---|
| *No password is configured...* | The `EXCELERATOR_PASSWORD` secret is missing. Re-paste the block from step 2. |
| *service account ... incomplete (missing: ...)* | Part of the key was pasted. Re-run `make_secrets_toml.py` and paste all of it. |
| *GCP_SERVICE_ACCOUNT_JSON ... isn't valid JSON* | Use the `[gcp_service_account]` block from the helper instead. |
| *PermissionDenied* when triggering or pulling | The service account is missing the Pub/Sub Publisher / Subscriber role (section 1). |
| *NotFound* | A topic or subscription name doesn't exist in that project - check `config.py`. |
| *Too many wrong passwords* | 8 wrong tries in 10 minutes locks everyone out for 5 minutes. Wait. |
| Page says the app is asleep | Click the wake button; it restarts in about a minute. |
| A report stays "waiting" | Same as the desktop app: the correlation ID is wrong, or the report isn't published yet. |

---

## 5. What was and wasn't tested

Tested: the sign-in gate, refusing to start when misconfigured, lockout, a full
run (trigger -> generate -> downloads -> zip) against a stand-in Pub/Sub client,
the secrets helper, and that the desktop app is unaffected.

**Not testable from here, so check these yourself on first deploy:** the real
Pub/Sub connection with your service account, and the Streamlit Community Cloud
build itself. The "safe first test" above is the quickest way to confirm both.
