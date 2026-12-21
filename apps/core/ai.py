"""Small, reusable Groq client wrapper for TenderPilot AI services."""
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


def get_groq_client():
    """Return a configured Groq client or a clear setup error."""
    if not settings.GROQ_API_KEY:
        raise ImproperlyConfigured(
            "GROQ_API_KEY is missing. Add your Groq API key to the local .env file."
        )

    try:
        from groq import Groq
    except ImportError as exc:
        raise ImproperlyConfigured(
            "The Groq SDK is not installed. Run: uv sync --active --all-groups --extra ai"
        ) from exc

    return Groq(api_key=settings.GROQ_API_KEY, timeout=60.0, max_retries=2)


def generate_chat_completion(messages, *, model=None, temperature=0.2):
    """Generate text from a list of role/content messages using Groq chat completions."""
    client = get_groq_client()
    response = client.chat.completions.create(
        model=model or settings.GROQ_MODEL,
        messages=list(messages),
        temperature=temperature,
    )
    return response.choices[0].message.content or ""
