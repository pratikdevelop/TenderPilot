# Supabase PostgreSQL + Groq setup

This guide configures TenderPilot to use Supabase for PostgreSQL and Groq for LLM inference. You do not need to install or pay for a separate PostgreSQL server.

## 1. Create a Supabase project

1. Create a project in the Supabase dashboard and choose the Free plan.
2. Set a strong database password and save it securely.
3. After the project is ready, open **Connect** and select **Session pooler**.
4. Copy the host, port, database, and username exactly as displayed. Do not construct the pooler hostname or username yourself.

Use Session pooler for the long-running Django development server when connecting from an IPv4-only network. It uses port 5432 and supports persistent sessions. The direct database endpoint is IPv6 by default; the transaction pooler on port 6543 is intended for short-lived/serverless connections.

## 2. Configure the local environment

Open the existing \`.env\` in the repository root. Keep real credentials local; never commit this file.

Set the following values using the values copied from Supabase's Session pooler panel:

\`\`\`dotenv
DB_ENGINE=postgresql
POSTGRES_DB=postgres
POSTGRES_USER=postgres.<YOUR_PROJECT_REF>
POSTGRES_PASSWORD=<YOUR_DATABASE_PASSWORD>
POSTGRES_HOST=<YOUR_SESSION_POOLER_HOST>
POSTGRES_PORT=5432
POSTGRES_SSLMODE=require
DB_CONN_MAX_AGE=60
\`\`\`

The username, host and port must match the Session pooler connection string exactly. If the database password contains special characters, using the separate \`POSTGRES_PASSWORD\` variable avoids manually URL-encoding it.

## 3. Enable pgvector

In the Supabase dashboard, open **Database -> Extensions**, search for \`vector\`, and enable it. Alternatively, run this in the Supabase SQL Editor:

\`\`\`sql
create extension if not exists vector with schema extensions;
\`\`\`

The current starter includes the pgvector Python package, but its domain models do not yet define embedding columns or vector search queries. Enabling the extension prepares the database for that later feature.

## 4. Test the database connection

With the project virtual environment active:

\`\`\`bash
python manage.py check
python manage.py migrate
python manage.py shell -c "from django.db import connection; connection.ensure_connection(); print('Database:', connection.vendor)"
\`\`\`

Expected final output:

\`\`\`text
Database: postgresql
\`\`\`

Migrations create the TenderPilot tables in your Supabase database. If the connection fails, verify the Session pooler host, port 5432, username (which includes the project reference), database password, and SSL mode.

## 5. Configure Groq

1. Create an API key in the Groq console.
2. Add it to your local \`.env\`:

\`\`\`dotenv
GROQ_API_KEY=<YOUR_GROQ_API_KEY>
GROQ_MODEL=openai/gpt-oss-20b
\`\`\`

3. Install the Groq SDK (Python 3.12 environment):

\`\`\`bash
uv sync --active --all-groups --extra ai
\`\`\`

4. Test the client:

\`\`\`bash
python manage.py shell
\`\`\`

Then run:

\`\`\`python
from apps.core.ai import generate_chat_completion

reply = generate_chat_completion([
    {"role": "user", "content": "Reply with: TenderPilot Groq connection works."}
])
print(reply)
\`\`\`

The model ID is configurable because hosted model availability and rate limits can change. Check the current model list and your account's limits in the Groq console.

## 6. Run Redis locally

Install Docker Engine and the Compose plugin if they are not already installed. Set a URL-safe value for \`REDIS_PASSWORD\` in \`.env\`, and use the same password in the host-side \`REDIS_URL\`:

\`\`\`dotenv
REDIS_PASSWORD=your-local-url-safe-password
REDIS_URL=redis://:your-local-url-safe-password@127.0.0.1:6379/0
\`\`\`

Start Redis:

\`\`\`bash
docker compose up -d redis
docker compose ps
\`\`\`

The Redis port is bound to localhost only. Django running directly on your laptop uses \`127.0.0.1:6379\`. Containerized Django services use the internal Redis hostname.

## Free-tier limitations

Supabase Free currently includes 500 MB database storage per project and may pause projects after a week of low activity. Free projects do not include automatic database backups. Treat it as a development/demo environment, export backups yourself, and do not rely on it for an always-on production service or confidential bid data.

Groq has account/model-specific free rate limits. It is not unlimited inference. Handle rate-limit responses and keep AI outputs advisory; deterministic rules and human review must make final eligibility and bid decisions.
