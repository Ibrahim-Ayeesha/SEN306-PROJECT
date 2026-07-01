"""
Custom DRF exception handler.

Ensures the frontend always receives a predictable JSON error shape:
    { "detail": "human readable message", "errors": {...optional field errors...} }

`detail` is the actual first error message pulled out of the validation
errors (e.g. "This email is already registered."), not a generic placeholder,
so the frontend toast/error text is always meaningful.
"""
from rest_framework.views import exception_handler


def _first_message(data):
    """Walk a DRF error payload (nested dicts/lists of strings) and return
    the first human-readable message found, or None."""
    if isinstance(data, str):
        return data
    if isinstance(data, list):
        for item in data:
            msg = _first_message(item)
            if msg:
                return msg
        return None
    if isinstance(data, dict):
        for value in data.values():
            msg = _first_message(value)
            if msg:
                return msg
        return None
    return None


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return response

    data = response.data
    if isinstance(data, dict) and "detail" in data and len(data) == 1:
        # Already in the shape we want (e.g. NotAuthenticated, PermissionDenied)
        return response

    # Field-level validation errors come back as {"field": ["msg", ...], ...}
    detail = _first_message(data) or "Request failed."
    response.data = {"detail": detail, "errors": data}
    return response