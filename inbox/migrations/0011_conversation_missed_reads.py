from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("inbox", "0010_conversation_change_notices"),
    ]

    operations = [
        migrations.AddField(
            model_name="conversation",
            name="missed_reads",
            field=models.PositiveSmallIntegerField(default=0),
        ),
    ]
