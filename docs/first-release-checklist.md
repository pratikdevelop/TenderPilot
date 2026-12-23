# TenderPilot v0.1.0 — first-release go/no-go checklist

This release is an invite-only pilot, not a public self-service SaaS launch.

## Product and workflow
- [ ] Pilot owner signs in with a verified Supabase identity.
- [ ] Pilot owner creates a workspace and invites exact verified email addresses.
- [ ] Invitation acceptance works for admin, member and viewer; expired, cancelled, reused and mismatched-email invitations are rejected.
- [ ] Owner/admin/member/viewer permissions are verified with real accounts.
- [ ] A user from one workspace cannot view, modify or download another workspace's bids, compliance items or company evidence.
- [ ] Tender records are curated and checked by an operator; source URL, reference, deadline, status and last-checked time are accurate.
- [ ] Bid creation, decisions, stages, checklist, reviewer assignment, evidence upload/download, human verification and activity history work end-to-end.
- [ ] AI output is advisory and never marks a requirement verified or approves a bid automatically.

## Security and data
- [ ] Production uses HTTPS, secure cookies, a strong unique Django secret, explicit allowed hosts and HTTPS CSRF origins.
- [ ] Supabase email confirmation and pilot invitation restrictions are enabled; only the publishable/anon key is exposed to browsers.
- [ ] Supabase callback/redirect URLs match the production domain.
- [ ] Database backups are enabled; a restore has been tested against a separate database.
- [ ] Company evidence is stored on private persistent storage, not a public static/media path.
- [ ] Evidence download requires an authenticated workspace member and returns attachment/no-store headers.
- [ ] SMTP invitation delivery is tested using real pilot mailboxes.
- [ ] Redis uses TLS and credentials are not committed.
- [ ] Logs and activity metadata do not expose passwords, access tokens, private notes or document contents.

## Operations
- [ ] CI passes on the exact release commit: tests, lint, migration drift, PostgreSQL migrations, Python compatibility and Docker build.
- [ ] Production image contains the collected static manifest; login, CSS and JavaScript assets load on the deployed domain.
- [ ] Django production deployment checks pass with real environment variables.
- [ ] Migrations run once as a release job before web and worker services start.
- [ ] Liveness and database readiness endpoints are monitored.
- [ ] Error monitoring, uptime alerting, backup alerts and an incident contact are configured.
- [ ] An owner and an invited member complete the production smoke test.
- [ ] Support contact, pilot limitations and data handling expectations are shared with pilot organizations.

## Release decision
Do not tag v0.1.0 until all required items are checked. Record any intentionally deferred item, its owner and mitigation. The catalogue is manually curated in this pilot; nationwide automated ingestion, malware scanning, billing, public signup and contractual uptime are out of scope.
