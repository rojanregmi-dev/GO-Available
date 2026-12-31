import uuid

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("api", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="Notification",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("recipient_user_id", models.UUIDField()),
                ("actor_user_id", models.UUIDField(blank=True, null=True)),
                ("kind", models.CharField(max_length=40)),
                ("subject_id", models.UUIDField(blank=True, null=True)),
                ("payload", models.JSONField(default=dict)),
                ("dedupe_key", models.CharField(max_length=120)),
                ("read_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={
                "indexes": [
                    models.Index(
                        fields=["recipient_user_id", "-created_at", "-id"],
                        name="social_notification_inbox",
                    ),
                    models.Index(
                        condition=models.Q(("read_at__isnull", True)),
                        fields=["recipient_user_id"],
                        name="social_unread_notifications",
                    ),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("recipient_user_id", "dedupe_key"),
                        name="social_notification_dedupe",
                    )
                ],
            },
        ),
    ]
