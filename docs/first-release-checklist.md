# TenderPilot first-release go/no-go checklist

Release type: **invite-only pilot / v0.1.0**  
Audience: a small number of known organizations and named users  
Release owner: assign one person before launch  
Production domain: record the approved HTTPS origin before configuring Supabase

This checklist is a release gate, not a statement that an item has been completed. Mark each item only after someone has verified it in the target environment.

## A. Scope and ownership

- [ ] Confirm that the first release is an invite-only pilot, not an open public SaaS launch.
- [ ] Name the release owner and technical incident contact.
- [ ] Select the pilot organizations and named workspace owners.
- [ ] Explain that the tender catalogue is curated and does not yet guarantee complete/current coverage of all Indian procurement sources.
- [ ] Explain that AI suggestions are advisory; people make final eligibility and bid decisions.
- [ ] Confirm which support channel pilot users should use.
- [ ] Confirm only approved bootstrap owners can create new pilot workspaces; invited teammates join existing workspaces through their email invitation.

## B. Infrastructure and secrets

- [ ] Create separate staging and production Supabase projects.
- [ ] Use a production database password and a least-privilege application database role.
- [ ] Store \`DJANGO_SECRET_KEY\`, database password, Redis credentials and Groq credentials in the host's secret manager.
- [ ] Set \`DJANGO_DEBUG=false\`, exact \`DJANGO_ALLOWED_HOSTS\`, exact HTTPS \`DJANGO_CSRF_TRUSTED_ORIGINS\`, and \`DJANGO_SECURE_SSL_REDIRECT=true\`.
- [ ] Set an HTTPS Supabase project URL and publishable/anon key; never provide a secret/service-role key to the browser.
- [ ] Keep email verification enabled in Supabase and TenderPilot.
- [ ] Set `SUPABASE_REQUIRE_PILOT_INVITATION=true` and configure `SUPABASE_PILOT_OWNER_EMAILS` with only the approved initial workspace-owner addresses.
- [ ] Verify a new Supabase identity without an approved owner address or active workspace invitation receives no Django user/session; verify invited users can sign up with the exact invited email.
- [ ] Configure Redis with TLS (\`rediss://\`) or confirm that the worker is not handling customer data.
- [ ] Configure a persistent private media volume shared between web and worker; confirm no public route/proxy points at it.
- [ ] Confirm CPU, memory, disk and container restart limits with the hosting provider.

## C. Authentication and email

- [ ] Set Supabase production Site URL to the exact HTTPS site origin.
- [ ] Add only the exact callback and reset-password redirect URLs to Supabase's allow-list.
- [ ] Verify signup, verification email, login, password recovery and password reset on the production domain.
- [ ] Verify that an unverified email cannot establish a Django session.
- [ ] Verify sign-out clears both the Supabase browser session and Django session.
- [ ] Configure SMTP with a verified sender; test invitation delivery, spam placement and bounce handling.
- [ ] Verify invite acceptance requires a signed-in account with the invited email address.
- [ ] Create the workspace invitation before the invitee signs up; confirm the invitee receives/uses the Supabase verification email and the workspace invitation email.
- [ ] Confirm the manual invitation-link fallback works but is not the only onboarding path.

## D. Data isolation and workspace permissions

- [ ] Create two test organizations with different owners.
- [ ] Confirm users cannot list, open, update or download records from the other organization.
- [ ] Confirm viewer access is read-only.
- [ ] Confirm only owners/admins can invite/manage team members and assign reviewers.
- [ ] Confirm only an assigned reviewer or owner/admin can update an assigned requirement.
- [ ] Confirm human verification is owner/admin-only in both the web app and Django admin.
- [ ] Confirm activity history is read-only and scoped to the parent bid workspace.
- [ ] Confirm no Supabase identity is automatically linked to a legacy Django user by matching email.
- [ ] Confirm an owner's and bid creator's existing Django foreign keys are preserved.

## E. Evidence documents

- [ ] Upload a valid PDF, PNG and JPEG under the 10 MB limit.
- [ ] Verify oversized files, unsupported extensions and mismatched file signatures are rejected.
- [ ] Verify a workspace member can download a file from their workspace.
- [ ] Verify an outsider receives no document bytes and cannot infer the private storage path.
- [ ] Confirm the reverse proxy and object storage do not expose \`MEDIA_ROOT\` publicly.
- [ ] Tell pilot users that uploads are not malware-scanned; accept files only from known users during the pilot.
- [ ] Back up media and restore at least one test file together with its database record.

## F. Database, migration and rollback

- [ ] Take a database backup/export immediately before release.
- [ ] Confirm restore access and perform a test restore into a separate project.
- [ ] Review \`python manage.py migrate --plan\` in the target environment.
- [ ] Run \`python manage.py migrate --noinput\` once as a release job.
- [ ] Confirm no unexpected migrations are pending afterward.
- [ ] Deploy an immutable image tag and retain the previous known-good image.
- [ ] Write down the forward-fix and rollback decision path for the additive reviewer/activity migrations.

## G. Functional smoke tests

- [ ] Login and open the dashboard.
- [ ] Create a workspace and edit its company profile.
- [ ] Invite a member and a viewer; accept each invitation.
- [ ] Open the tender library, search/filter a tender and open its details.
- [ ] Start a bid, update decision/stage/reference/amount and view it in the pipeline.
- [ ] Review requirement statuses, attach evidence, assign/reassign a reviewer and verify a requirement.
- [ ] Confirm the bid activity timeline records the actions and the actor.
- [ ] Verify mobile navigation, forms, empty states, access-denied and not-found pages.
- [ ] Check \`/health/live/\` and \`/health/ready/\` through the load balancer.

## H. Operational go/no-go

- [ ] \`python manage.py check --deploy\` passes in the production environment.
- [ ] GitHub Actions passes tests, lint, migrations, Python 3.8 compatibility and production image build.
- [ ] Protect `deployment` (and `main` if it is used for releases): require pull requests and successful `test` and `legacy-python38` checks; disallow force-pushes and branch deletion.
- [ ] Web and worker logs are visible to the operator; alerts exist for failed health checks and elevated 5xx rates.
- [ ] PostgreSQL and media backups are configured and restore-tested.
- [ ] Privacy notice, terms, support contact, data retention and incident response have been reviewed by the responsible business/legal owner.
- [ ] The release owner signs off on known limitations and authorizes the pilot invitations.

## Pilot account onboarding

The production session bridge provisions a new Django user only when the verified Supabase email is either in `SUPABASE_PILOT_OWNER_EMAILS` (initial workspace owners) or has a non-expired, unused `OrganizationInvitation`. Existing `SupabaseIdentity` mappings continue to work. Matching a legacy Django user email is never sufficient. A workspace owner should create the workspace invitation before the invitee signs up; the invitee must use that same email address and then accept the workspace invitation. Local development defaults to open signup.

## Known limitations that must be disclosed

The pilot uses a curated tender catalogue; it does not guarantee comprehensive or real-time tender ingestion. There is no production malware-scanning/document extraction pipeline, no complete public API, no billing, no enterprise SSO and no contractual uptime SLA. AI outputs are advisory and require human review.
