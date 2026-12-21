# Organization workspaces

The deployment branch provides an initial Django-backed organization workspace and team-access flow.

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
- The invitation URL is displayed once after creation. Copy and share it with the invited person using a trusted channel.
- This slice does not send invitation emails automatically. A future email-delivery integration can use the same invitation model and acceptance endpoint.

## Local setup

After pulling the deployment branch, activate the project virtual environment and apply the migration:

    python manage.py migrate
    python manage.py check
    python manage.py runserver

Open /workspaces/ after signing in. The dashboard also links to the workspace list.

## Routes

- /workspaces/ — list and create workspaces
- /workspaces/<workspace-id>/ — workspace profile and team
- /workspaces/<workspace-id>/invite/ — create a team invitation (POST)
- /workspaces/invitations/<token>/accept/ — accept a matching invitation (GET/POST)

All workspace routes require Django session authentication. Workspace detail access is restricted to the owner and recorded members.
