"""Turn a ``DATABASE_URL`` string into a Django ``DATABASES`` entry.

Supported forms::

    sqlite:///var/anvil.sqlite3            (relative to the project root)
    sqlite:////absolute/path/anvil.sqlite3
    postgres://user:password@host:5432/dbname
    postgresql://user:password@host/dbname?sslmode=require
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse


def parse_database_url(url: str, base_dir: Path) -> dict:
    parsed = urlparse(url)
    scheme = parsed.scheme.lower()

    if scheme == "sqlite":
        raw_path = unquote(url[len("sqlite://") :])
        if raw_path.startswith("//"):
            db_path = Path(raw_path[1:])
        else:
            db_path = base_dir / raw_path.lstrip("/")
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": str(db_path),
            "OPTIONS": {"timeout": 20},
        }

    if scheme in {"postgres", "postgresql", "pgsql"}:
        options = {key: values[-1] for key, values in parse_qs(parsed.query).items()}
        return {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": unquote(parsed.path.lstrip("/")),
            "USER": unquote(parsed.username or ""),
            "PASSWORD": unquote(parsed.password or ""),
            "HOST": parsed.hostname or "localhost",
            "PORT": str(parsed.port or 5432),
            "OPTIONS": options,
            "CONN_MAX_AGE": 60,
        }

    raise ValueError(f"Unsupported DATABASE_URL scheme {scheme!r}. Use sqlite:/// or postgres://")
