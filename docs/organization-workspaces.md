# Organization workspaces

The deployment branch provides a Django-backed organization workspace and team-access flow.

## Workspace ownership

- A workspace is owned by one existing Django User through Organization.owner.
- Creating a workspace also creates an OrganizationMembership with the owner role.
- Migration 0003_organization_membership_invitation backfills owner memberships for workspaces that existed before this feature.
- Existing foreign keys such as Bid.created_by and Organization.owner remain attached to the same Django user rows.

## Roles

| Role | Workspace access | Team administration |
| --- | --- | --- |
| Owner | View workspace | Invite admins, members and viewers; change roles; remove members; cancel invitations |
| Admin | View workspace | Invite members and viewers; manage members and viewers; cannot manage admins |
| Member | View workspace | No team administration |
| Viewer | View workspace | No team administration |

The member and viewer roles are persisted and shown in the workspace interface. Tender and bid operations must apply organization-scoped queryset filtering and role checks when those workflows are added; the workspace UI alone is not a substitute for those controls.

## Invitations

- Owners can invite admins, members or viewers. Admins can invite members or viewers.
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
