# TenderPilot v0.1.0 — first-release go/no-go checklist

This release is an invite-only pilot, not a public self-service SaaS launch.

## Product and workflow
- [ ] Pilot owner signs in with a verified Supabase identity.
- [ ] Pilot owner creates a workspace, can edit its company profile, and invites exact verified email addresses.
- [ ] Company GSTIN/PAN formats are validated and the PAN embedded in a GSTIN must match the separate PAN field.
- [ ] Owners/admins can upload, verify and reopen company evidence from the workspace-level library before starting a bid; members/viewers can only view and download it.
- [ ] Workspace-level profile and evidence changes appear in the audit trail.
- [ ] Invitation acceptance works for admin, member and viewer; expired, cancelled, reused and mismatched-email invitations are rejected.
- [ ] Owner/admin/member/viewer permissions are verified with real accounts.
- [ ] A user from one workspace cannot view, modify or download another workspace's bids, compliance items or company evidence.
- [ ] Tender records are curated and checked by an operator; source URL, reference, deadline, status and last-checked time are accurate.
- [ ] Bid creation, decisions, stages, checklist, reviewer assignment, evidence upload/download, human verification and activity history work end-to-end.
- [ ] Dashboard deadline queue shows only the signed-in user's active bid deadlines, not another workspace's private bid links or no-bid/submitted records.
- [ ] AI Tender Brief and Eligibility Match is tested on a representative tender PDF with page references and verbatim source quotes.
- [ ] AI reports show an out-of-date warning when tender content, company profile, selected evidence, verification or evidence expiry changes.
- [ ] Reviewed AI requirements can be imported into the bid compliance checklist; repeat imports are idempotent, viewers are denied, stale reports are rejected and other workspaces stay isolated.
- [ ] AI provider requests are limited per member and workspace; unchanged report reuse does not consume a provider attempt.
- [ ] AI data-sharing consent is required; selected evidence is workspace-scoped and identifier redaction is checked.
- [ ] Workspace owners/admins can verify and reopen company evidence; the reviewer and timestamp are audited. Expired or missing-file evidence cannot be verified.
- [ ] AI does not mark a requirement verified or approve a bid automatically; an admin reviews all findings.

## Security and data
- [ ] Production uses HTTPS, secure cookies, a strong unique Django secret, explicit allowed hosts and HTTPS CSRF origins.
- [ ] Supabase email confirmation and pilot invitation restrictions are enabled; only the publishable/anon key is exposed to browsers.
- [ ] Supabase callback/redirect URLs match the production domain.
- [ ] Database backups are enabled; a restore has been tested against a separate database.
- [ ] Company evidence is stored on a private persistent disk mounted at `/app/media` (or a private object-storage backend), not a public static/media path.
- [ ] Evidence download requires an authenticated workspace member and returns attachment/no-store headers.
- [ ] SMTP invitation delivery is tested using real pilot mailboxes, or the invitation-link fallback is tested and the operating process is documented.
- [ ] GROQ_API_KEY is stored only in Render's environment when AI is enabled; never in Git or browser code.
- [ ] Redis credentials are not committed; a Redis/Celery worker is deployed only if background tasks are introduced.
- [ ] Logs and activity metadata do not expose passwords, access tokens, private notes or document contents.

## Operations
- [ ] CI passes on the exact release commit: tests, lint, migration drift, PostgreSQL migrations, Python compatibility, Docker build, Compose config and Render Blueprint validation.
- [ ] Production image contains the collected static manifest; login, CSS and JavaScript assets load on the deployed domain.
- [ ] Render's pre-deploy migration command succeeds with the production Supabase connection.
- [ ] Render liveness and database readiness endpoints return success.
- [ ] Persistent-disk backups, database backups, error monitoring, uptime alerting and an incident contact are configured.
- [ ] An owner and an invited member complete the production smoke test.
- [ ] Support contact, pilot limitations and data handling expectations are shared with pilot organizations.

## Release decision
Do not tag v0.1.0 until all required items are checked. Record any intentionally deferred item, its owner and mitigation. The catalogue is manually curated in this pilot; nationwide automated ingestion, malware scanning, billing, public signup and contractual uptime are out of scope.
