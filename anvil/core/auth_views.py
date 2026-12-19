"""Sign-in: "keep me signed in" and a limit on repeated failed attempts."""

from __future__ import annotations

import hashlib

from django.conf import settings
from django.contrib.auth import views as auth_views
from django.core.cache import cache

# Each limit counts failures inside a sliding window of ANVIL_LOGIN_LOCKOUT_MINUTES.
# Per username + address: stops guessing one account's password. Per address alone, set
# much higher, so many people signing in through one office proxy are not locked out
# together, while one machine trying many accounts still is.
PER_ACCOUNT_LIMIT_KEY = "LOGIN_MAX_FAILURES"
PER_ADDRESS_FACTOR = 10

LOCKED_MESSAGE = "Too many failed sign-ins. Wait {minutes} minutes, then try again."


def _client_address(request) -> str:
    return request.META.get("REMOTE_ADDR", "") or "unknown"


def _keys(request, username: str) -> tuple[str, str]:
    address = _client_address(request)
    account = hashlib.sha256(f"{username.strip().lower()}|{address}".encode()).hexdigest()[:32]
    return f"anvil:login-fail:account:{account}", f"anvil:login-fail:address:{address}"


class LoginView(auth_views.LoginView):
    template_name = "registration/login.html"

    def _limits(self) -> tuple[int, int, int]:
        per_account = settings.ANVIL["LOGIN_MAX_FAILURES"]
        return per_account, per_account * PER_ADDRESS_FACTOR, settings.ANVIL["LOGIN_LOCKOUT_MINUTES"] * 60

    def _locked(self, username: str) -> bool:
        per_account, per_address, _ = self._limits()
        if per_account <= 0:
            return False
        account_key, address_key = _keys(self.request, username)
        return cache.get(account_key, 0) >= per_account or cache.get(address_key, 0) >= per_address

    def _count_failure(self, username: str) -> None:
        _, _, window = self._limits()
        for key in _keys(self.request, username):
            cache.add(key, 0, window)
            try:
                cache.incr(key)
            except ValueError:  # expired between add and incr
                cache.set(key, 1, window)

    def post(self, request, *args, **kwargs):
        username = request.POST.get("username", "")
        if self._locked(username):
            # An unbound form: the password is not even checked while the limit holds.
            form = self.get_form_class()(self.request)
            context = self.get_context_data(
                form=form, locked_message=LOCKED_MESSAGE.format(minutes=settings.ANVIL["LOGIN_LOCKOUT_MINUTES"])
            )
            return self.render_to_response(context, status=429)
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        self._count_failure(self.request.POST.get("username", ""))
        return super().form_invalid(form)

    def form_valid(self, form):
        response = super().form_valid(form)
        account_key, _ = _keys(self.request, form.get_user().get_username())
        cache.delete(account_key)
        if self.request.POST.get("remember") == "1":
            self.request.session.set_expiry(settings.ANVIL["REMEMBER_ME_DAYS"] * 24 * 3600)
        else:
            # Ends when the browser closes; the server still drops it after ANVIL_SESSION_HOURS.
            self.request.session.set_expiry(0)
        return response
