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
5. **Laptop:** add this line to the `.env` file in the project folder (use your address):

   ```
   PUBLIC_ORIGIN=https://your-laptop.tail1234.ts.net
   ```

6. Restart the app: close both Mentor AI windows and double-click `start-mentor.bat`.

## Every day

1. On the laptop, double-click **`start-mentor.bat`** (or leave it running).
2. On the phone, make sure Tailscale is on, then open your `https://…ts.net` address.
3. For voice conversations, allow the microphone when asked, then tap the wave button.
4. Optional: browser menu → **Add to Home Screen**, so it opens like an app.

## Without Tailscale: same home Wi-Fi

If the phone and laptop are on the same Wi-Fi, you can skip Tailscale:

1. Double-click `start-mentor.bat`. The app window prints addresses like `http://192.168.29.250:5173`.
2. One time, allow port 5173 through Windows Firewall (run in an **admin** PowerShell):

   ```powershell
   New-NetFirewallRule -DisplayName "Mentor AI (Wi-Fi)" -Direction Inbound -Protocol TCP -LocalPort 5173 -Action Allow -Profile Private,Public
   ```

3. On the phone, open that `http://192.168.x.x:5173` address.

Limits: this is plain `http`, so phones **block the microphone** (voice mode), notifications and a proper "Add to Home Screen" app; text chat works. The address can change when the router restarts (reserve it in your router's DHCP settings to keep it fixed). Anyone on the same Wi-Fi can open the app, so only use this on your own home network.

## Keep the laptop reachable

- Settings → System → Power: set **Sleep when plugged in** to **Never**; with the lid closed, choose **Do nothing** under "lid close action" (Control Panel → Power Options).
- Keep it plugged in and on Wi-Fi. If the laptop is off or asleep, the phone cannot reach the mentor.

## If something doesn't work

| Problem | Fix |
|---|---|
| Phone can't open the address | Tailscale on? Laptop awake? `start-mentor.bat` windows open? |
| "Cross-site requests are not allowed" | `PUBLIC_ORIGIN` must exactly match the address (https, no trailing slash); restart the app |
| "Blocked request. This host is not allowed" | The address must end in `.ts.net` (already allowed in `frontend/vite.config.ts`) |

**Privacy:** there is no password, so keep this on Tailscale only. Never use `tailscale funnel` or a public tunnel.
