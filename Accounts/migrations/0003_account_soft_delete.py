from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("Accounts", "0002_pushdevice"),
    ]

    operations = [
        migrations.AddField(
            model_name="account",
            name="deleted_at",
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
        migrations.AddIndex(
            model_name="account",
            index=models.Index(
                fields=["owner", "deleted_at"],
                name="account_owner_deleted_idx",
            ),
        ),
    ]
