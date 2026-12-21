# Supabase PostgreSQL + Groq setup

This guide configures TenderPilot to use Supabase for PostgreSQL and Groq for LLM inference. You do not need to install or pay for a separate PostgreSQL server.

## 1. Create a Supabase project

1. Create a project in the Supabase dashboard and choose the Free plan.
2. Set a strong database password and save it securely.
3. After the project is ready, open **Connect** and select **Session pooler**.
4. Copy the host, port, database, and username exactly as displayed. Do not construct the pooler hostname or username yourself.

Use Session pooler for the long-running Django development server when connecting from an IPv4-only network. It uses port 5432 and supports persistent sessions. The direct database endpoint is IPv6 by default; the transaction pooler on port 6543 is intended for short-lived/serverless connections.

## 2. Configure the local environment

Open the existing `.env` in the repository root. Keep real credentials local; never commit this file.

Set the following values using the values copied from Supabase's Session pooler panel:

```dotenv
DB_ENGINE=postgresql
POSTGRES_DB=postgres
POSTGRES_USER=postgres.<YOUR_PROJECT_REF>
POSTGRES_PASSWORD=<YOUR_DATABASE_PASSWORD>
POSTGRES_HOST=<YOUR_SESSION_POOLER_HOST>
POSTGRES_PORT=5432
POSTGRES_SSLMODE=require
DB_CONN_MAX_AGE=60
```

The username, host and port must match the Session pooler connection string exactly. If the database password contains special characters, using the separate `POSTGRES_PASSWORD` variable avoids manually URL-encoding it.

## 3. Enable pgvector

In the Supabase dashboard, open **Database -> Extensions**, search for `vector`, and enable it. Alternatively, run this in the Supabase SQL Editor:

```sql
create extension if not exists vector with schema extensions;
```

The current starter includes the pgvector Python package, but its domain models do not yet define embedding columns or vector search queries. Enabling the extension prepares the database for that later feature.

## 4. Test the database connection

With the project virtual environment active:

```bash
python manage.py check
python manage.py migrate
python manage.py shell -c "from django.db import connection; connection.ensure_connection(); print('Database:', connection.vendor)"
```

Expected final output:

```text
Database: postgresql
```

Migrations create the TenderPilot tables in your Supabase database. If the connection fails, verify the Session pooler host, port 5432, username (which includes the project reference), database password, and SSL mode.

## 5. Configure Groq

1. Create an API key in the Groq console.
2. Add it to your local `.env`:

```dotenv
GROQ_API_KEY=<YOUR_GROQ_API_KEY>
GROQ_MODEL=openai/gpt-oss-20b
```

3. Install the Groq SDK (Python 3.12 environment):

```bash
uv sync --active --all-groups --extra ai
```

4. Test the client:

```bash
python manage.py shell
```

Then run:

```python
from apps.core.ai import generate_chat_completion

reply = generate_chat_completion([
    {"role": "user", "content": "Reply with: TenderPilot Groq connection works."}
])
print(reply)
```

The model ID is configurable because hosted model availability and rate limits can change. Check the current model list and your account's limits in the Groq console.

## 6. Configure Redis Cloud

1. In the Redis Cloud database list, select **Connect** for your database.
2. Copy the exact public endpoint host and port from the connection wizard.
3. Find the default user's password in the database Configuration/Security section. Do not share it in chat or commit it.
4. Add this URL to `.env`:

```dotenv
REDIS_URL=redis://default:URL_ENCODED_PASSWORD@YOUR_REDIS_CLOUD_HOST:YOUR_REDIS_CLOUD_PORT/0
```

Use the exact host and port shown by Redis Cloud; do not assume port 6379. Redis URLs use the `redis://username:password@host:port/db` form. If the password contains reserved URL characters such as `@`, `:`, `/`, `#`, or `%`, percent-encode the password before inserting it in the URL.

**Free-tier TLS warning:** the Redis Cloud Free 30 MB Essentials plan does not support TLS. Use `redis://`, not `rediss://`, for this plan. Treat it as a learning/demo cache and do not send confidential tender content or sensitive task arguments through it. Paid Essentials supports TLS; configure `rediss://` and the required certificate verification when using a TLS-enabled database.

Django and Celery already read the same `REDIS_URL` for the task broker and result backend. Docker Compose passes this URL to the web, migration, and worker containers; it does not start a local Redis server.

Test the connection from the active Python 3.12 environment:

```bash
python manage.py shell -c "from django.conf import settings; import redis; r = redis.from_url(settings.REDIS_URL, socket_connect_timeout=5, socket_timeout=5); print('Redis PING:', r.ping())"
```

Expected output is `Redis PING: True`. Then start the Django development server and, in a second terminal, a Celery worker:

```bash
python manage.py runserver
celery -A config worker --loglevel=INFO
```

## Free-tier limitations

Supabase Free currently includes 500 MB database storage per project and may pause projects after a week of low activity. Free projects do not include automatic database backups. Treat it as a development/demo environment, export backups yourself, and do not rely on it for an always-on production service or confidential bid data.

Groq has account/model-specific free rate limits. It is not unlimited inference. Handle rate-limit responses and keep AI outputs advisory; deterministic rules and human review must make final eligibility and bid decisions.
