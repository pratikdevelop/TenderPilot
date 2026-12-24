"""Small, reusable Groq client helpers for TenderPilot AI services."""
import json

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


def get_groq_client():
    """Return a configured Groq client or a clear setup error."""
    if not settings.GROQ_API_KEY:
        raise ImproperlyConfigured(
            "GROQ_API_KEY is missing. Add the Groq API key to the deployment environment."
        )

    try:
        from groq import Groq
    except ImportError as exc:
        raise ImproperlyConfigured(
            "The Groq SDK is not installed. Install the optional ai dependency group."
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


def generate_structured_completion(
    messages, *, schema_name, schema, model=None, temperature=0.1
):
    """Return a JSON object constrained by a strict JSON Schema response format."""
    client = get_groq_client()
    response = client.chat.completions.create(
        model=model or settings.GROQ_MODEL,
        messages=list(messages),
        temperature=temperature,
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": schema_name,
                "strict": True,
                "schema": schema,
            },
        },
    )
    message = response.choices[0].message
    if getattr(message, "refusal", None):
        raise ValueError("The AI provider declined this analysis request.")
    content = message.content or ""
    try:
        result = json.loads(content)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("The AI provider returned an unreadable structured response.") from exc
    if not isinstance(result, dict):
        raise ValueError("The AI provider returned an unexpected response format.")
    return result
