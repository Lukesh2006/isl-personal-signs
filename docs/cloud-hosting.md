# Cloud hosting: Vercel + hosted PocketBase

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
    API -- "server-only login" --> PB[("🗄️ Hosted PocketBase<br/>users · sign_examples<br/>(frames + video, per email)")]
    Browser -- "sign in / sign up" --> PB
```

- `cloud/public/` – the login page (`/login`) and the teach/recognize page (`/`).
  MediaPipe runs in the browser (`js/features.js`, same features as `landmarks.py`).
- `cloud/api/` – the Vercel Python function. `_core.py` is the matching logic
  (a numpy-only copy of `engine.py`, checked by `tests/test_cloud.py`);
  `_pocketbase.py` talks to PocketBase.
- A sign joins the team vocabulary once it has **3 examples** in total (from anyone).
  Signs are pooled by name, so "hello" taught by two people is one sign.

## 1. Hosted PocketBase

1. Create a free PocketBase instance at a PocketBase host such as
   [pockethost.io](https://pockethost.io) (sign up there yourself). Note its address,
   e.g. `https://your-name.pockethost.io`.
2. Open `https://your-name.pockethost.io/_/` and create your superuser
   (your own email and a strong password).
3. Create a **second superuser just for the website** (dashboard → *System* →
   `_superusers` → *New record*), e.g. `server@your-domain` with a long random password.
   This is the login Vercel will use.
4. On your computer, create the collection (asks for your superuser password):

   ```bash
   python cloud/setup_pocketbase.py https://your-name.pockethost.io you@example.com
   ```

   It creates `sign_examples` (owner, owner_email, label, kind, frames, gate, clip)
   where people can only list their own records, and saving/deleting is
   superuser-only (done by the website after the quality check).

## 2. Vercel

1. In Vercel: **Add New → Project → Import** `Lukesh2006/isl-personal-signs`.
2. **Root Directory:** `cloud`. Framework preset: **Other**. No build command.
3. **Environment variables:**

   | Name | Value |
   |---|---|
   | `PB_URL` | `https://your-name.pockethost.io` |
   | `PB_SUPERUSER_EMAIL` | the website's superuser email (step 1.3) |
   | `PB_SUPERUSER_PASSWORD` | its password |

4. Deploy, then open `https://<project>.vercel.app/api/health` – it should say `"status": "ok"`.

## 3. The address signs.signbridgeco.xyz

`signs.signbridgeco.xyz` currently goes through the Cloudflare Tunnel to the Ubuntu laptop.

1. Cloudflare → *Zero Trust* → *Networks* → *Tunnels* → your tunnel → *Public hostnames*:
   delete the `signs` hostname (keep `db` only if you still use the laptop's PocketBase).
2. Vercel project → *Settings* → *Domains* → add `signs.signbridgeco.xyz`.
3. Cloudflare → *DNS*: add the record Vercel shows (a `CNAME signs → cname.vercel-dns.com`),
   with the proxy **off** (grey cloud, "DNS only").

## Check it works

- `https://signs.signbridgeco.xyz/login` shows the sign-in page.
- Create an account → the page greets you, *Your signs* is empty.
- Teach two signs with 3 clips each → *Team signs* shows 2.
- A teammate with a new account sees no signs listed, but **Recognize** finds yours.
- In the PocketBase dashboard, `sign_examples` lists every clip with the owner's email.

## Limits worth knowing

- Anyone with the link can create an account. To make it invite-only, set the
  `users` collection's *Create rule* to superusers only and add mates from the dashboard.
- Recognition loads every example; this is fine for a team (hundreds of clips).
- Password-reset emails need SMTP configured in the PocketBase settings.
