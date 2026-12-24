# Generated for workspace-level company profile and evidence management.
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("organizations", "0004_companydocument_verified_at"),
    ]

    operations = [
        migrations.AddField(
            model_name="companydocument",
            name="updated_at",
            field=models.DateTimeField(auto_now=True, default=django.utils.timezone.now),
            preserve_default=False,
        ),
        migrations.CreateModel(
            name="OrganizationActivity",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event_type", models.CharField(
                    choices=[
                        ("profile_updated", "Company profile updated"),
                        ("evidence_uploaded", "Company evidence uploaded"),
                        ("evidence_verified", "Company evidence verified"),
                        ("evidence_reopened", "Company evidence verification reopened"),
                    ],
                    max_length=32,
                )),
                ("summary", models.CharField(max_length=300)),
                ("details", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                    related_name="organization_activity_events", to=settings.AUTH_USER_MODEL,
                )),
                ("organization", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE, related_name="activities",
                    to="organizations.organization",
                )),
            ],
            options={
                "ordering": ["-created_at", "-id"],
                "indexes": [models.Index(
                    fields=["organization", "-created_at"], name="org_activity_timeline_idx"
                )],
            },
        ),
    ]
