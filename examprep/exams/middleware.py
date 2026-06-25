"""
exams/middleware.py
"""
from .models import ActivityLog


class ActivityLogMiddleware:
    """
    Lightweight request logger powering the admin dashboard's
    "daily visitors" / "recent activity" widgets. Deliberately does
    NOT log every request (that would bloat the table); login/logout
    events are logged explicitly from the relevant views instead.
    This middleware only tags requests with the client IP for use
    elsewhere (e.g. anti-cheat violation logging).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.client_ip = self._get_client_ip(request)
        response = self.get_response(request)
        return response

    @staticmethod
    def _get_client_ip(request):
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            return x_forwarded_for.split(',')[0].strip()
        return request.META.get('REMOTE_ADDR')
