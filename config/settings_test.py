"""Settings used by the automated test suite (pytest).

Fixed, throwaway keys are set here so tests never touch your real ``.env``.
"""

import os
import tempfile

_TEST_DATA = tempfile.mkdtemp(prefix="anvil-test-")

os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-secret-key-not-for-real-use-0123456789")
os.environ.setdefault("ANVIL_VAULT_KEY", "q2n1Yt0Jq0m9bXk3cVq3cF7mY0b6dW8rY1s2t3u4v5w=")
os.environ["ANVIL_DATA_DIR"] = _TEST_DATA
os.environ.setdefault("ANVIL_ASSERT_TIMEOUT_MS", "2500")
os.environ.setdefault("ANVIL_ACTION_TIMEOUT_MS", "3000")

from config.settings import *  # noqa: E402,F401,F403

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.path.join(_TEST_DATA, "test.sqlite3"),
        "OPTIONS": {"timeout": 20},
    }
}
