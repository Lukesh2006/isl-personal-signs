# Cloud hosting: Vercel + Supabase (both free)

The cloud version runs with **no laptop switched on**. Everyone signs in with their
own account; each person sees only the signs they taught, but recognition uses
**every teammate's** examples.

```mermaid
flowchart LR
    subgraph Browser["📱 / 💻 Each teammate's browser"]
        CAM["Camera 2.5 s clip"] --> MP["MediaPipe in the browser<br/>278 numbers per frame"]
    end
    MP -- "16 frames + video" --> API
    subgraph Vercel["▲ Vercel · signs.signbridgeco.xyz"]
        PAGES["/login · / (teach & recognize)"]
        API["/api · Python + numpy<br/>quality check · DTW"]
    end
    API -- "server-only secret key" --> SB[("🗄️ Supabase<br/>Auth users · sign_examples table<br/>sign-clips bucket (videos)")]
    Browser -- "sign in / sign up" --> SB
```

- `cloud/public/` – the login page (`/login`) and the teach/recognize page (`/`).
  MediaPipe runs in the browser (`js/features.js`, same features as `landmarks.py`).
- `cloud/api/` – the Vercel Python function. `_core.py` is the matching logic
  (a numpy-only copy of `engine.py`, checked by `tests/test_cloud.py`);
  `_supabase.py` talks to Supabase.
- `cloud/supabase_setup.sql` – creates the table, its access rule and the video bucket.
- A sign joins the team vocabulary once it has **3 examples** in total (from anyone).
  Signs are pooled by name, so "hello" taught by two people is one sign (and
  "thankyou" and "thank you" are two different signs: pick the name from the list).
- `cloud/tune.py` – accuracy report on the team's examples ([docs/accuracy.md](accuracy.md)).
- `cloud/import_old_signs.py` – copies clips taught with the laptop engine into an account.

Pages: **Teach a sign** (3+ clips per sign), **Recognize** (one clip, or **Live**
for one sign after another with speech and playback), **Show a sign** (type
words, the recordings play in order: a person's own clip when they have one,
otherwise a teammate's).

## 1. Supabase

1. Sign up at [supabase.com](https://supabase.com) (GitHub sign-in is easiest) and
   create a **New project**: name `signbridge`, a strong database password (keep it
   safe; the site doesn't need it), region **Mumbai** (closest to India), Free plan.
2. **SQL Editor → New query**: paste all of `cloud/supabase_setup.sql` and press **Run**.
   The last lines should show `table ready` and `bucket ready 1`.
3. **Authentication → Sign In / Providers → Email**: turn **Confirm email off** and save.
   (Supabase's built-in email only reaches the project's own team members, so
   mates would never receive the confirmation link.)
4. **Authentication → URL Configuration**: Site URL `https://signs.signbridgeco.xyz`;
   add the redirect URLs `https://signs.signbridgeco.xyz/login` and
   `https://*.vercel.app/login`.
5. **Project Settings → API Keys**: note the **Publishable key** (`sb_publishable_…`)
   and create/reveal a **Secret key** (`sb_secret_…`). The older *anon* and
   *service_role* keys work too. The project address (`https://xxxx.supabase.co`)
   is under **Project Settings → Data API**.

Never put the secret key in the website code, in GitHub or in a chat: it can read
and delete everything. It only goes into Vercel's settings.

## 2. Vercel

1. In Vercel: **Add New → Project → Import** `Lukesh2006/isl-personal-signs`.
2. **Root Directory:** `cloud`. Framework preset: **Other**. No build command.
3. **Environment variables:**

   | Name | Value |
   |---|---|
   | `SUPABASE_URL` | `https://xxxx.supabase.co` |
   | `SUPABASE_PUBLISHABLE_KEY` | the publishable key (public, sent to browsers) |
   | `SUPABASE_SECRET_KEY` | the secret key (server only) |
   | `CRON_SECRET` | optional: any long random text |
| `GEMINI_API_KEY` | optional: a Google AI Studio key; AI sentences where the grammar rules give up (`cloud/api/_ai.py`). Only the sign words and the language code are sent. |
| `GEMINI_MODEL` | optional: a model name; otherwise the newest Flash-Lite/Flash model of the key is used |

4. Deploy, then open `https://<project>.vercel.app/api/health` – it should say `"status": "ok"`.

`vercel.json` adds a daily cron (06:00 UTC) that calls `/api/keepalive`, a one-row
query, so the free Supabase project is not paused after 7 days without use. If it
ever is paused anyway, press **Restore** on the Supabase dashboard; nothing is lost.

## 3. The address signs.signbridgeco.xyz

`signs.signbridgeco.xyz` currently goes through the Cloudflare Tunnel to the Ubuntu laptop.

1. Cloudflare → *Zero Trust* → *Networks* → *Tunnels* → your tunnel → *Public hostnames*:
   delete the `signs` hostname.
2. Vercel project → *Settings* → *Domains* → add `signs.signbridgeco.xyz`.
3. Cloudflare → *DNS*: add the record Vercel shows (a `CNAME signs → cname.vercel-dns.com`
   or similar), with the proxy **off** (grey cloud, "DNS only").

## Check it works

- `https://signs.signbridgeco.xyz/login` shows the sign-in page.
- Create an account → the page greets you, *Your signs* is empty.
- Teach two signs with 3 clips each → *Team signs* shows 2.
- A teammate with a new account sees no signs listed, but **Recognize** finds yours.
- Supabase → *Table Editor* → `sign_examples` lists every example with the owner's
  email; *Storage* → `sign-clips/<user id>/<sign>/` holds the videos.

## A starting vocabulary from the INCLUDE dataset

[INCLUDE](https://zenodo.org/records/4010759) (Sridhar et al., ACM Multimedia
2020, CC-BY-4.0) has about 9 videos per sign by several signers for 110 ISL
signs. Importing it gives every teammate a vocabulary from day one: their own
signing of those words is usually recognized or at least asked about, and
"Show a sign" can play them.

```bash
# 1. features for every video (two passes: find where the hands are up, then
#    sample 16 frames inside that part). About 40 minutes for 954 videos.
python cloud/import_include.py extract --root /path/to/include --categories Greetings Pronouns People Adjectives
# 2. check what would be uploaded, then upload (asks for the secret key)
python cloud/import_include.py upload --root /path/to/include --dry-run
python cloud/import_include.py upload --root /path/to/include --clips-per-sign 2
```

The upload creates one account, `isl.reference@signbridgeco.xyz`, with a random
password (nobody logs in as it). The two most typical videos of each sign are
re-encoded to small 480p clips (needs `pip install imageio-ffmpeg`) so they can
be played back; the other examples carry only the numbers. Credit the dataset
where the clips are shown.

Signs pool by name: if someone taught `thankyou` before the reference set's
`thank_you` arrived, merge them with
`python cloud/rename_sign.py thankyou "thank you"`.

## The signing avatar

"Show a sign" plays a 3D figure rather than a recording whenever a motion file
exists for the sign. The motions are real recorded movements: the mini-project's
`src/isl_avatar/retarget.py` turned the MediaPipe landmarks of every INCLUDE
video into avatar joint positions (shoulders, elbows, wrists and 21 joints per
hand, 25 fps), and `models/isl_avatar_motion_v3/selector.json` names the most
typical take per sign. `cloud/export_motions.py` copies those into
`cloud/public/motions/<sign>.json` (110 signs, ~45 KB each) and lists them in
`cloud/api/_motion_labels.py`, so the server can sign back those words even
before anyone on the team has taught them. `cloud/public/js/avatar.js` draws
the figure with three.js. Signs without a motion fall back to the recording.

```bash
python cloud/export_motions.py --project /path/to/mini_project   # after re-running the retargeting
```

## Free-plan limits

| Limit | Enough for |
|---|---|
| 500 MB database | about 12,000 examples (frames are ~40 KB each) |
| 1 GB file storage | about 2,000–5,000 clips of 2.5 s |
| 50,000 monthly users | far more than a team |
| Paused after 7 days unused | prevented by the daily keep-alive |

If the video storage fills up, clips can be moved to Google Drive; recognition only
needs the frames in the table.

## Worth knowing

- Anyone with the link can create an account. To stop new sign-ups, turn off
  *Allow new users to sign up* under Authentication → Sign In / Providers and add
  mates yourself under Authentication → Users → *Add user*.
- **Forgot password** emails need a custom SMTP sender (Authentication → Emails →
  SMTP, e.g. a free Brevo or Resend account). Without it, reset a mate's password
  from Authentication → Users.
- Deleting a user in Supabase also deletes their examples (the clips stay in Storage).
- Recognition loads every example; this is fine for a team (thousands of clips).
