"""Authenticated, deterministic fields for references with uniqueness constraints."""

from base64 import urlsafe_b64decode, urlsafe_b64encode

from cryptography.hazmat.primitives.ciphers.aead import AESSIV
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import models


def cipher():
    if not settings.FIELD_KEY:
        raise ImproperlyConfigured(
            "Missing FIELD_KEY. Restore it before opening an existing database."
        )
    key = bytes.fromhex(settings.FIELD_KEY)
    if len(key) != 64:
        raise ImproperlyConfigured("FIELD_KEY requires 64 random bytes.")
    return AESSIV(key)


class ProtectedText(models.TextField):
    def context(self):
        return [b"digipay.v1", self.model._meta.db_table.encode(), self.column.encode()]

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        if value is None:
            return None
        return urlsafe_b64encode(
            cipher().encrypt(value.encode(), self.context())
        ).decode()

    def from_db_value(self, value, expression, connection):
        if value is None:
            return None
        return cipher().decrypt(urlsafe_b64decode(value), self.context()).decode()
