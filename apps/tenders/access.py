from django.db.models import Q

from .models import Tender


def workspace_visible_tenders(workspace, *, include_archived=False):
    """Return shared catalogue tenders plus uploads owned by exactly this workspace."""
    queryset = Tender.objects.filter(
        Q(organization__isnull=True) | Q(organization=workspace)
    )
    if not include_archived:
        queryset = queryset.filter(archived_at__isnull=True)
    return queryset
