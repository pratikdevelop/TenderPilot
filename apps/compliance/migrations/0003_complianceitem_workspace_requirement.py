# Generated for curated and workspace-private AI compliance requirements.
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("compliance", "0002_complianceitem_reviewer_assignment"),
        ("tenders", "0004_workspace_tender_requirement"),
    ]

    operations = [
        migrations.AddField(
            model_name="complianceitem",
            name="workspace_requirement",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="compliance_items",
                to="tenders.workspacetenderrequirement",
            ),
        ),
        migrations.AlterField(
            model_name="complianceitem",
            name="requirement",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="compliance_items",
                to="tenders.tenderrequirement",
            ),
        ),
        migrations.RemoveConstraint(
            model_name="complianceitem",
            name="uniq_bid_requirement_compliance",
        ),
        migrations.AddConstraint(
            model_name="complianceitem",
            constraint=models.UniqueConstraint(
                condition=models.Q(("requirement__isnull", False)),
                fields=("bid", "requirement"),
                name="uniq_bid_requirement_compliance",
            ),
        ),
        migrations.AddConstraint(
            model_name="complianceitem",
            constraint=models.UniqueConstraint(
                condition=models.Q(("workspace_requirement__isnull", False)),
                fields=("bid", "workspace_requirement"),
                name="uniq_bid_workspace_requirement_compliance",
            ),
        ),
        migrations.AddConstraint(
            model_name="complianceitem",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(requirement__isnull=False, workspace_requirement__isnull=True)
                    | models.Q(requirement__isnull=True, workspace_requirement__isnull=False)
                ),
                name="comp_item_one_requirement_source",
            ),
        ),
    ]
