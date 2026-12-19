# Share the demo safely

The local Docker setup can be shared on the internet through a Cloudflare tunnel. Before you send
the link to anyone, do the steps under "Before sharing".

## Before sharing

1. **Set an admin password.** In `backend/.env` add `ADMIN_PASSWORD=` followed by a long password
   only you know. On the next start the demo admin (`admin@propertycheck.demo`) signs in only with
   it, and the sign-in page stops offering the admin button. This also works on a database that
   was seeded earlier.
2. **Optional: cap AI use.** If Gemini is on, set `AI_DAILY_CALL_LIMIT` (for example `300`) so a
   public link can't run up a bill. Over the limit the app uses its non-AI fallbacks.
3. **Optional: hide the demo buttons.** `SHOW_DEMO_LOGINS=false` removes the one-click demo
   accounts from the sign-in page. Set `DEMO_PASSWORD` too if you want those accounts private.
4. Restart: `docker compose up -d --build`.

Already handled by the app:

- Sessions can't be forged. Outside production, a weak or well-known `JWT_SECRET` (such as the
  compose default) is replaced by a random one kept in the storage volume (`.jwt_secret`).
- Visitors can't delete the shared demo accounts.
- Paid Landeed requests stay blocked unless `LANDEED_ALLOW_PAID_REQUESTS=true`.
- Failed sign-ins are limited to 10 per 15 minutes per account.

Visitors who use the same demo account see each other's searches and uploads, so treat anything
done in a demo account as public.

## Getting a link

**Quick link (free, changes on every restart):**

```
docker compose --profile share up -d
docker compose logs tunnel
```

The log shows an address ending in `trycloudflare.com`. It changes whenever the tunnel restarts,
for example after the PC reboots.

**Fixed address (needs a domain on Cloudflare):**

1. Add your domain to a free Cloudflare account.
2. In Cloudflare Zero Trust, go to Networks → Tunnels → Create a tunnel (type Cloudflared).
   Copy the token it shows.
3. Add a public hostname, for example `demo.yourdomain.in`, pointing to `http://web:3000`.
4. Create `tunnel.env` next to `docker-compose.yml` with one line: `TUNNEL_TOKEN=` followed by the
   token. It is gitignored; never commit it.
5. `docker compose --profile share-fixed up -d`.

The address stays the same across restarts. The PC still has to be on for the site to work.
