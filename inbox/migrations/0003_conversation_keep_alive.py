from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("inbox", "0002_conversation_send_paused"),
    ]

    operations = [
        migrations.AddField(
            model_name="conversation",
            name="keep_alive",
            field=models.BooleanField(default=False),
        ),
    ]
