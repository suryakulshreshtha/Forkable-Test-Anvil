# 🚢 Running Anvil for a team

For one person, `python scripts/dev.py` is all you need. For a team on a shared machine or server, follow this checklist.

## ✅ Checklist

| # | Item | How |
|---|---|---|
| 1 | Use PostgreSQL | [configuration → PostgreSQL](configuration.md#-using-postgresql-for-teams) |
| 2 | Turn off debug mode | `DJANGO_DEBUG=false` |
| 3 | Set your host name | `DJANGO_ALLOWED_HOSTS=anvil.example.com` and `DJANGO_CSRF_TRUSTED_ORIGINS=https://anvil.example.com` |
| 4 | Serve over HTTPS | Put the app behind your company's reverse proxy or load balancer with a TLS certificate |
| 5 | Keep secrets out of the repo | `.env` stays on the server only; restrict its file permissions |
| 6 | Back up the vault key | Store `ANVIL_VAULT_KEY` in your password manager or secrets store |
| 7 | Collect static files | `python manage.py collectstatic` (files go to `var/staticfiles/`; let the proxy serve `/static/` from there) |
| 8 | Use a production web server | Django's `runserver` is for development only. Choose a WSGI server your team supports, review it, and add it to `supply-chain/policy.json` before installing |
| 9 | Run at least one worker as a service | `python manage.py anvil_worker` under systemd (Linux), launchd (macOS) or a Windows service wrapper; restart on failure |
| 10 | Install browser system libraries (Linux) | `python -m playwright install --with-deps chromium` |
| 11 | Limit target hosts | Settings → 🛡️ Execution safety: list only test/staging hosts |
| 12 | Back up data | Database dumps plus the `ANVIL_DATA_DIR` folder (screenshots, traces) |
| 13 | Turn on HSTS once HTTPS works | `ANVIL_HSTS_SECONDS=31536000` |
| 14 | Know how sign-in limits are counted | Failed sign-ins are counted in Django's in-memory cache, so each web server process counts on its own and a restart resets the counts. With several processes the real limit is the per-process limit times the number of processes; set `CACHES` to a shared cache in your settings if you need one exact limit |

## 🔁 Upgrading

| Step | Command |
|---|---|
| Get the new code | `git pull` |
| Update packages | `pip install -r requirements.txt` (plus `requirements-postgres.txt`) |
| Check the policy | `python scripts/check_supply_chain.py` |
| Update the database | `python manage.py migrate` |
| Update static files | `python manage.py collectstatic --no-input` |
| Restart the web server and the worker(s) | depends on your service manager |

## 📈 Scaling

- More workers = more runs in parallel. Start extra `anvil_worker` processes; with PostgreSQL they safely share the queue.
- Keep SQLite to a single worker.
- Evidence files grow over time; delete old run folders under `var/media/evidence/` if space runs low (the run's record stays in the database).
