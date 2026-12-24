# Generated for workspace-private AI tender requirements.
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("tenders", "0003_ai_report_source_freshness"),
    ]

    operations = [
        migrations.CreateModel(
            name="WorkspaceTenderRequirement",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("source_fingerprint", models.CharField(db_index=True, max_length=64)),
                ("source_index", models.PositiveSmallIntegerField()),
                ("category", models.CharField(
                    choices=[
                        ("eligibility", "Eligibility"),
                        ("financial", "Financial"),
                        ("technical", "Technical"),
                        ("document", "Document"),
                        ("delivery", "Delivery"),
                        ("other", "Other"),
                    ],
                    default="other",
                    max_length=20,
                )),
                ("clause_reference", models.CharField(blank=True, max_length=100)),
                ("description", models.TextField()),
                ("mandatory", models.BooleanField(default=True)),
                ("source_document", models.CharField(blank=True, max_length=255)),
                ("source_page", models.PositiveIntegerField(blank=True, null=True)),
                ("source_quote", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("analysis", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="requirements",
                    to="tenders.tenderworkspaceanalysis",
                )),
            ],
            options={
                "ordering": ["category", "source_index", "id"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("analysis", "source_fingerprint", "source_index"),
                        name="uniq_ai_workspace_requirement_version",
                    )
                ],
            },
        ),
    ]
