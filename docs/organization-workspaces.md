# Organization workspaces

The deployment branch provides a Django-backed organization workspace and team-access flow.

## Workspace ownership

- A workspace is owned by one existing Django User through Organization.owner.
- Creating a workspace also creates an OrganizationMembership with the owner role.
- Migration 0003_organization_membership_invitation backfills owner memberships for workspaces that existed before this feature.
- Existing foreign keys such as Bid.created_by and Organization.owner remain attached to the same Django user rows.

## Roles

| Role | Workspace access | Team administration | Bid and compliance data |
| --- | --- | --- | --- |
| Owner | View workspace | Full team administration | View, create, edit and delete |
| Admin | View workspace | Invite/manage members and viewers | View, create, edit and delete |
| Member | View workspace | No team administration | View, create and edit |
| Viewer | View workspace | No team administration | View only |

## Data isolation and access rules

- Tender, TenderDocument and TenderRequirement are shared procurement-source records. They are not partitioned by workspace. Tender administration remains platform/staff-managed; a public tender catalogue is a separate feature.
- Bid records are private to their organization. A user's bid queryset must be filtered through apps.organizations.access.organizations_for_user or filter_by_user_workspaces.
- ComplianceItem records inherit their workspace from bid__organization. Their admin queryset and bid/evidence-document choices are scoped to workspaces the current user can write to.
- CompanyDocument records are scoped to their organization. Only owners and admins can add, edit or delete company documents; all workspace members can view them.
- Django admin uses WorkspaceScopedAdminMixin for organization-owned records. A regular staff user sees only workspaces where they have a membership; Django superusers retain platform-operator access.
- Organization profile and team records are also filtered to the current user's workspaces. Memberships and invitations remain managed through the workspace UI, not through generic admin edits.
- When implementing a new view, API endpoint, task or export, scope the base queryset before looking up a user-supplied record ID. Never fetch a Bid or ComplianceItem globally and rely only on hiding its link in the UI.
- When creating or moving a Bid, verify the acting user can write to the selected organization. A ComplianceItem's evidence document must belong to the same workspace as its bid, and its requirement must belong to the bid's tender.

The current project does not yet expose bid/tender CRUD pages or API endpoints; the safeguards in this milestone protect the existing admin interface and provide reusable helpers for those future routes. These are application-level safeguards, not a claim of PostgreSQL row-level security.

## Invitations

- Owners can invite admins, members or viewers. Admins can invite members and viewers.
- An invitation is valid for seven days and can be accepted only by a signed-in account whose email matches the invited address.
- Invitation tokens are random, single-use values. Only a SHA-256 hash is stored in the database.
- When SMTP is configured, TenderPilot emails the invitation link to the invited address. If email is not configured or delivery fails, the creator receives a warning and can copy the one-time link from the workspace page.
- When an invitee opens an invitation link while signed out, the login/signup flow preserves the invitation destination. After authentication, the invitee returns to the invitation page, accepts it, and sees a joined-workspace confirmation.
- SMTP is configured with EMAIL_HOST, EMAIL_PORT, EMAIL_HOST_USER, EMAIL_HOST_PASSWORD, EMAIL_USE_TLS (or EMAIL_USE_SSL), and DEFAULT_FROM_EMAIL in the environment. See .env.example for the names; use credentials supplied by your email provider.

## Local setup

After pulling the deployment branch, activate the project virtual environment and apply migrations:

    python manage.py migrate
    python manage.py check
    python manage.py runserver

Open /workspaces/ after signing in. The dashboard also links to the workspace list.

## Routes

- /workspaces/ — list and create workspaces
- /workspaces/<workspace-id>/ — workspace profile and team
- /workspaces/<workspace-id>/invite/ — create and email a team invitation (POST)
- /workspaces/invitations/<token>/accept/ — view and accept a matching invitation (GET/POST)

All workspace routes require Django session authentication. Workspace detail access is restricted to the owner and recorded members.
