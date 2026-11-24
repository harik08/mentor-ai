# Using Mentor AI on your phone

Your laptop runs the app; your phone reaches it privately through **Tailscale**, a free private network between your own devices. Nothing is opened to the internet, and you get a real HTTPS address, which phones require for the microphone, notifications and "Add to Home Screen".

## One-time setup (about 10 minutes)

1. **Laptop:** install Tailscale from <https://tailscale.com/download/windows> and sign in.
2. **Phone:** install the Tailscale app (App Store / Play Store) and sign in with the **same account**. Turn it on.
3. **Laptop:** in the Tailscale admin page (<https://login.tailscale.com/admin/dns>), enable **MagicDNS** and **HTTPS Certificates**.
4. **Laptop:** open a terminal and run:

   ```bash
   tailscale serve --bg 5173
   ```

   It prints your address, like `https://your-laptop.tail1234.ts.net`. Copy it.
5. **Laptop:** add these two lines to the `.env` file in the project folder (use your address):

   ```
   PUBLIC_ORIGIN=https://your-laptop.tail1234.ts.net
   SESSION_COOKIE_SECURE=true
   ```

6. Restart the app: close both Mentor AI windows and double-click `start-mentor.bat`.

## Every day

1. On the laptop, double-click **`start-mentor.bat`** (or leave it running).
2. On the phone, make sure Tailscale is on, then open your `https://…ts.net` address.
3. Sign in once with your password (from `.private/owner-login.txt`); it stays signed in for 30 days.
4. Optional: browser menu → **Add to Home Screen**, so it opens like an app.

## Keep the laptop reachable

- Settings → System → Power: set **Sleep when plugged in** to **Never**; with the lid closed, choose **Do nothing** under "lid close action" (Control Panel → Power Options).
- Keep it plugged in and on Wi-Fi. If the laptop is off or asleep, the phone cannot reach the mentor.

## If something doesn't work

| Problem | Fix |
|---|---|
| Phone can't open the address | Tailscale on? Laptop awake? `start-mentor.bat` windows open? |
| "Cross-site requests are not allowed" or sign-in loops | `PUBLIC_ORIGIN` must exactly match the address (https, no trailing slash); restart the app |
| "Blocked request. This host is not allowed" | The address must end in `.ts.net` (already allowed in `frontend/vite.config.ts`) |
| Locked out after wrong passwords | Wait 15 minutes |
