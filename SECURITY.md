# 🔒 Security policy

## Reporting a vulnerability

Please **do not** open a public issue for security problems. Use GitHub's private reporting instead: open the repository's **Security** tab → **Report a vulnerability**. (Repository owners: enable it under *Settings → Code security → Private vulnerability reporting*.)

Include what you found, how to reproduce it, and the impact you expect. You will get an acknowledgement, and a fix or mitigation plan, as soon as the maintainer can review it.

## Supported versions

| Version | Supported |
|---|---|
| 0.1.x | ✅ |

## Hardening notes for operators

- Keep `DJANGO_DEBUG=false` on shared servers and serve over HTTPS.
- Protect `.env`; back up `ANVIL_VAULT_KEY` separately.
- Give Jira and Azure DevOps tokens the smallest scopes listed in [docs/integrations.md](docs/integrations.md).
- Restrict target hosts in Settings → Execution safety.
- Keep `ANVIL_TRACE_WITH_SECRETS=false` unless traces are stored somewhere as safe as the secrets.

See [docs/architecture.md](docs/architecture.md) for the full security model.
