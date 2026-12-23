# 🐳 Running Anvil with Docker

The fastest way to try Forkable-Test-Anvil without installing Python, Playwright or a
database locally.

## ▶️ One command

```bash
docker compose up
```

The first run builds the image (a few minutes — it downloads Chromium), then:

1. A `migrate` job runs the database migrations and creates the first admin account,
   generating a Django secret key, a vault key (encrypts stored API keys and secret
   test data) and a random admin password on its very first run, and saving all three
   in the `anvil-data` volume so later runs reuse them.
2. It prints the admin username and where to find the password:
   ```text
   ============================================================
    Forkable-Test-Anvil: sign in at http://localhost:8000
    Username: admin
    Password: see /data/.docker-secrets.env (ANVIL_ADMIN_PASSWORD)
   ============================================================
   ```
   That file lives inside the `anvil-data` volume; see [below](#-finding-the-generated-password)
   for how to read it from your host.
3. The `web` and `worker` services start. Open <http://localhost:8000> and sign in.

Stop everything with `Ctrl+C`, or `docker compose down` to also stop it in the
background. Your data (database, screenshots, traces) stays in the `anvil-data` volume
either way; `docker compose down -v` deletes it.

## 🔑 Finding the generated password

```bash
docker compose run --rm migrate cat /data/.docker-secrets.env
```

Or set your own instead of using the generated one — add to a `.env` file next to
`docker-compose.yml` (this one is read by `docker compose` itself, not by Anvil; do not
confuse it with the project's own `.env.example`-based file used outside Docker):

```bash
# .env
ANVIL_ADMIN_USERNAME=me
```

The password still comes from the generated secrets file on first run; to set it
yourself instead, delete the volume before the first `up` and pass it through
`docker-compose.yml`'s `migrate` service environment as `ANVIL_ADMIN_PASSWORD`, the
same variable `anvil_setup --no-input` reads outside Docker (see
[docs/configuration.md](configuration.md)).

## 🧪 The demo shop

```bash
docker compose --profile demo up
```

Starts the practice shop with its 5 planted bugs on <http://localhost:8765> alongside
the main app (sign-in: `demo_user` / `demo-pass-123` — that account is in the demo
shop's own fake database, unrelated to your Anvil admin account).

## ⚙️ Configuration

Every variable in [docs/configuration.md](configuration.md) can be set the same way,
either in a `.env` file next to `docker-compose.yml` or exported before `docker compose
up`. A few are already set by `docker-compose.yml` itself and can be overridden the
same way:

| Variable | Compose default | Notes |
|---|---|---|
| `DJANGO_DEBUG` | `true` | Set `false` once you're done trying it out; see [docs/deployment.md](deployment.md) for what else that checklist asks for (HTTPS, a real WSGI server, etc.) — this compose file is for trying Anvil out, not for exposing it on the internet as-is |
| `ANVIL_BIND` | `127.0.0.1` | Which address the app (port 8000) and demo shop (port 8765) are published on. The default keeps them on this computer only, because the stack starts with debug pages on. Set `0.0.0.0` to reach them from other machines, after following [docs/deployment.md](deployment.md) |
| `DJANGO_ALLOWED_HOSTS` | `127.0.0.1,localhost` | Add your host name if you access it some other way |
| `DATABASE_URL` | `sqlite:////data/anvil.sqlite3` | Four slashes: an absolute path inside the `anvil-data` volume. Point this at a PostgreSQL server instead for a team (see [docs/configuration.md](configuration.md#-using-postgresql-for-teams)); `requirements-postgres.txt` is already installed in the image |
| `ANVIL_ADMIN_USERNAME` | `admin` | Only used the first time the `migrate` job creates the account |

## 🛠️ Building and rebuilding

```bash
docker compose build          # after changing requirements.txt or the code
docker compose up --build     # build then start
```

`docker compose ps` shows the `web` container as healthy once its login page answers.

Each version tag (`v0.2.0` and later) also publishes the image to the GitHub Container
Registry, through `.github/workflows/publish-image.yml`:

```bash
docker pull ghcr.io/suryakulshreshtha/forkable-test-anvil:v0.2.0
```

## ❗ Troubleshooting

| Symptom | Likely cause |
|---|---|
| `web` keeps restarting, logs show a database error | `migrate` hasn't finished yet or failed — check `docker compose logs migrate` |
| Changes to `DATABASE_URL` seem ignored | Compose only re-reads `.env`/exported variables on `docker compose up`; restart it, and remember three slashes is a path *inside the container* relative to `/app`, not `/data` — use four slashes for an absolute path |
| Browser tests or AI calls from inside the container can't reach the internet | Docker's own network settings (proxies, firewalls), not Anvil — same `requests`-based HTTP calls as a normal install, see [docs/troubleshooting.md](troubleshooting.md) |
| Lost the admin password and the secrets file | Create a new admin: `docker compose run --rm migrate python manage.py anvil_setup` (interactive) or `anvil_setup --username someone --no-input` with `ANVIL_ADMIN_PASSWORD` set |
