# Organization workspaces and bid management

TenderPilot's deployment branch provides a workspace-first application for managing tender opportunities and organization-owned bid work.

## Workspace ownership and identity

- A workspace is owned by one existing Django User through Organization.owner.
- Creating a workspace also creates an OrganizationMembership with the owner role.
- Migration 0003_organization_membership_invitation backfills owner memberships for workspaces that existed before the workspace feature.
- Existing foreign keys such as Bid.created_by and Organization.owner remain attached to the same Django user rows.
- Supabase Auth remains the sign-in provider. SupabaseIdentity maps a verified Supabase UUID to the existing Django User row; workspace and bid foreign keys continue to reference Django users.

## Roles

| Role | Workspace access | Team administration | Bid workspace |
| --- | --- | --- | --- |
| Owner | View | Invite and manage team | View, create, edit |
| Admin | View | Invite/manage members and viewers | View, create, edit |
| Member | View | No team administration | View, create, edit |
| Viewer | View | No team administration | View only |

Generic Django admin delete permissions remain limited to owners/admins for organization-owned records. The bid web flow deliberately has no delete action.

## Tender and bid workflow

- Tender, TenderDocument and TenderRequirement are shared procurement-source records. They are not partitioned by organization.
- Signed-in users must enter a workspace they belong to before browsing its tender library.
- The tender library supports keyword search across title, authority, department, location and source reference, plus source, status and deadline filters. Results are paginated.
- Tender detail shows source metadata, extracted requirements and linked source documents. The source notice opens in a separate tab.
- Owners, admins and members can start a bid workspace from an open tender. Viewers can browse but cannot create or edit bids.
- Starting a bid is duplicate-safe: each organization can have one Bid per Tender, enforced by the existing unique database constraint.
- Bid workspaces are private to their organization. The bid pipeline supports search, decision and stage filters, plus pagination.
- Bid details allow authorized members to update the go/no-go decision, pipeline stage, internal reference, proposed amount and internal notes. The creator and timestamps are server-controlled.
- The bid detail page includes the requirement checklist, evidence library, status updates, and owner/admin verification controls.
- Closed or past-deadline tenders cannot start new bids. Existing bid records remain accessible to their workspace members.

## Bid compliance and evidence workflow

- Opening a bid materializes a checklist item for each extracted TenderRequirement. The unique bid/requirement constraint makes this safe to repeat as new source clauses are extracted.
- Members, admins and owners can update a requirement's progress and attach an uploaded company document from the same workspace. Changing progress or evidence clears any previous human verification so an earlier review cannot silently carry forward.
- Only workspace owners and admins can assign or reassign reviewers and mark a requirement as human verified or reopen its review. Reviewers must be owners, admins or members of the same workspace; viewers and external users cannot be assigned. Assigned members can update their own requirements, while owners/admins retain override access. Verification records the Django user and timestamp; AI assessment text remains advisory and is never treated as approval.
- Owners and admins can upload company evidence in PDF, PNG or JPEG format, up to 10 MB per file. The upload form checks the extension and file signature, and the document is stored on the private media volume.
- Every company-document download first checks membership in the workspace and then streams the file as an attachment. The application does not expose a public media URL. Keep MEDIA_ROOT private in production and do not configure a reverse proxy or object store to serve company documents directly.
- Evidence choices are restricted to files belonging to the current workspace. The model also validates that a compliance item points to a requirement from its bid's tender and a document from its own organization.

## Reviewer assignment and bid activity

- Every compliance item can have one current reviewer. Assignment, reassignment and unassignment are performed by workspace owners/admins; the reviewer picker only offers users with owner, admin or member access to the current workspace.
- An assigned member can update the requirement's progress and evidence. Other members cannot edit that assigned item; owners/admins retain override access. Viewers remain read-only.
- BidActivity records bid creation and updates, checklist creation, requirement progress/evidence changes, reviewer assignments, evidence uploads, and human verification/reopening. Each event records its actor, timestamp, event type, concise summary and structured metadata.
- Activity summaries never copy the contents of internal bid notes or uploaded files. The timeline is paginated and visible only to users who can access the parent bid workspace.
- The activity stream is also available as a read-only, workspace-scoped Django admin model. The product workflow does not expose edit or delete actions for activity events.

## Data isolation and access rules

- Bid records are filtered through apps.organizations.access.organizations_for_user or filter_by_user_workspaces before a user-supplied record ID is opened.
- Tender records remain shared; opening a tender still requires access to the workspace in the URL.
- ComplianceItem records inherit their workspace from bid__organization. Their admin queryset and bid/evidence-document choices are scoped to workspaces the current user can write to; reviewer assignment is restricted to current-workspace owners/admins/members.
- BidActivity inherits its workspace from bid__organization and is visible only through the same workspace-scoped bid or admin query.
- A ComplianceItem's evidence document must belong to the same organization as its bid, and its requirement must belong to the bid's tender.
- CompanyDocument records are scoped to their organization. Only owners and admins can add, edit or delete company documents; all workspace members can view them.
- Django admin uses WorkspaceScopedAdminMixin for organization-owned records. Regular staff users see only workspaces where they have the relevant membership role; Django superusers retain platform-operator access.
- Memberships and invitations remain managed through the workspace UI, not through generic admin edits. Invitation records in admin are only visible in workspaces where the user is an owner/admin.
- When implementing a new API, background task, export or file-serving endpoint, apply the same workspace scope before fetching a record. Hiding an unlinked record in the UI is not an access control.
- These are Django application-level safeguards. They are not PostgreSQL row-level security policies.

## Invitations

- Owners can invite admins, members or viewers. Admins can invite members and viewers.
- An invitation is valid for seven days and can be accepted only by a signed-in account whose email matches the invited address.
- Invitation tokens are random, single-use values. Only a SHA-256 hash is stored in the database.
- When SMTP is configured, TenderPilot emails the invitation link to the invited address. If email is not configured or delivery fails, the creator receives a warning and can copy the one-time link from the workspace page.
- When an invitee opens an invitation link while signed out, the login/signup flow preserves the invitation destination. After authentication, the invitee returns to the invitation page, accepts it, and sees a joined-workspace confirmation.
- SMTP is configured with EMAIL_HOST, EMAIL_PORT, EMAIL_HOST_USER, EMAIL_HOST_PASSWORD, EMAIL_USE_TLS (or EMAIL_USE_SSL), and DEFAULT_FROM_EMAIL in the environment. See .env.example for the names; use credentials supplied by your email provider.

## Local setup

After pulling the deployment branch, activate the project virtual environment:

    python manage.py migrate
    python manage.py check
    pytest
    python manage.py runserver

The reviewer assignment and bid activity features add migrations for compliance assignment fields and the BidActivity timeline model. The existing migrations for workspace membership and invitations still need to be applied on a database that has not already received them:

    python manage.py migrate

Sign in through Supabase Auth, create or open a workspace, then use the workspace navigation to open the tender library or bid pipeline.

## Workspace routes

- /workspaces/ — list and create workspaces
- /workspaces/<workspace-id>/ — workspace overview, profile and team
- /workspaces/<workspace-id>/tenders/ — shared tender library scoped to a workspace session
- /workspaces/<workspace-id>/tenders/<tender-id>/ — tender detail and extracted requirements
- /workspaces/<workspace-id>/tenders/<tender-id>/start-bid/ — start or open the organization's bid (POST)
- /workspaces/<workspace-id>/bids/ — organization-owned bid pipeline
- /workspaces/<workspace-id>/bids/<bid-id>/ — bid details, compliance checklist and evidence library
- /workspaces/<workspace-id>/bids/<bid-id>/compliance/<item-id>/verify/ — owner/admin human review action (POST)
- /workspaces/<workspace-id>/bids/<bid-id>/compliance/<item-id>/assign/ — owner/admin reviewer assignment action (POST)
- /workspaces/<workspace-id>/documents/<document-id>/download/ — membership-checked private document download (GET)
- /workspaces/<workspace-id>/invite/ — create and email a team invitation (POST)
- /workspaces/invitations/<token>/accept/ — view and accept a matching invitation (GET/POST)

All workspace routes require Django session authentication. Workspace and bid access is restricted to the owner and recorded members, with write actions restricted by workspace role.
