# Generated for durable workspace/member AI usage protection.
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("organizations", "0005_workspace_company_profile_evidence"),
        ("tenders", "0004_workspace_tender_requirement"),
    ]

    operations = [
        migrations.CreateModel(
            name="TenderAIUsage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("source_fingerprint", models.CharField(max_length=64)),
                ("status", models.CharField(
                    choices=[
                        ("pending", "Pending"),
                        ("succeeded", "Succeeded"),
                        ("failed", "Failed"),
                    ],
                    default="pending",
                    max_length=12,
                )),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("finished_at", models.DateTimeField(blank=True, null=True)),
                ("organization", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="tender_ai_usage_events",
                    to="organizations.organization",
                )),
                ("tender", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="ai_usage_events",
                    to="tenders.tender",
                )),
                ("user", models.ForeignKey(
                    blank=True,
                    null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="tender_ai_usage_events",
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={
                "ordering": ["-created_at", "-id"],
                "indexes": [
                    models.Index(
                        fields=["organization", "created_at"],
                        name="ai_usage_org_created_idx",
                    ),
                    models.Index(
                        fields=["user", "created_at"],
                        name="ai_usage_user_created_idx",
                    ),
                ],
            },
        ),
    ]
