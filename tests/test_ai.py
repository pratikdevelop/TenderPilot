import pytest
from django.core.exceptions import ImproperlyConfigured

from apps.core.ai import get_groq_client


def test_groq_client_requires_api_key(settings):
    settings.GROQ_API_KEY = ""
    with pytest.raises(ImproperlyConfigured, match="GROQ_API_KEY"):
        get_groq_client()
