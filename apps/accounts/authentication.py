from django.conf import settings

from rest_framework import exceptions
from rest_framework.authentication import CSRFCheck

from rest_framework_simplejwt.authentication import JWTAuthentication


def enforce_csrf(request):
    """
    Enforce Django CSRF validation on cookie-authenticated endpoints.
    Respects DRF test client's `_dont_enforce_csrf_checks` flag when testing
    without explicit CSRF enforcement, while strictly enforcing in production
    and when `APIClient(enforce_csrf_checks=True)` is used.
    """
    raw_request = getattr(request, "_request", request)
    if getattr(raw_request, "_dont_enforce_csrf_checks", False):
        return

    check = CSRFCheck(lambda req: None)
    check.process_request(raw_request)
    reason = check.process_view(raw_request, None, (), {})
    if reason:
        raise exceptions.PermissionDenied(f"CSRF Failed: {reason}")


class CookieJWTAuthentication(JWTAuthentication):

    def authenticate(self, request):
        raw_token = request.COOKIES.get(
            settings.JWT_ACCESS_COOKIE
        )

        if raw_token is None:
            return None

        validated_token = self.get_validated_token(
            raw_token
        )

        user = self.get_user(validated_token)
        self.enforce_csrf(request)

        return (
            user,
            validated_token,
        )

    def enforce_csrf(self, request):
        check = CSRFCheck(
            lambda req: None
        )

        check.process_request(request)

        reason = check.process_view(
            request,
            None,
            (),
            {},
        )

        if reason:
            raise exceptions.PermissionDenied(
                f"CSRF Failed: {reason}"
            )
