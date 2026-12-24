# Generated for AI report source-freshness tracking.
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("tenders", "0002_tenderworkspaceanalysis"),
    ]

    operations = [
        migrations.AddField(
            model_name="tenderdocument",
            name="updated_at",
            field=models.DateTimeField(auto_now=True, default=django.utils.timezone.now),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="tenderworkspaceanalysis",
            name="source_versions",
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
