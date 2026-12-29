import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("organizations", "0005_workspace_company_profile_evidence"),
        ("tenders", "0005_tender_ai_usage"),
    ]

    operations = [
        migrations.AddField(
            model_name="tender",
            name="organization",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="uploaded_tenders",
                to="organizations.organization",
            ),
        ),
        migrations.AddField(
            model_name="tender",
            name="uploaded_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="uploaded_tenders",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="tender",
            name="archived_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="tender",
            name="source",
            field=models.CharField(
                choices=[
                    ("cppp", "Central Public Procurement Portal"),
                    ("gem", "Government e-Marketplace"),
                    ("state", "State e-procurement portal"),
                    ("other", "Other source"),
                    ("workspace_upload", "Workspace upload"),
                ],
                max_length=16,
            ),
        ),
        migrations.AlterField(
            model_name="tender",
            name="source_url",
            field=models.URLField(blank=True, max_length=1000),
        ),
        migrations.AddIndex(
            model_name="tender",
            index=models.Index(
                fields=["organization", "status", "submission_deadline"],
                name="tender_org_status_deadline_idx",
            ),
        ),
        migrations.AddConstraint(
            model_name="tender",
            constraint=models.CheckConstraint(
                check=(
                    models.Q(source="workspace_upload", organization__isnull=False)
                    | (
                        ~models.Q(source="workspace_upload")
                        & models.Q(organization__isnull=True)
                    )
                ),
                name="tender_ws_source_ck",
            ),
        ),
    ]
