from django.db import migrations, models


def stickers_to_emoji(apps, schema_editor):
    """The fire emoji is the sending method for now: schedules that still say
    sticker are switched. The emoji text itself is left as the owner set it."""
    Schedule = apps.get_model("streaks", "Schedule")
    Schedule.objects.filter(kind="sticker").update(kind="emoji")


class Migration(migrations.Migration):
    dependencies = [("streaks", "0002_sendrun")]

    operations = [
        migrations.AlterField(
            model_name="schedule",
            name="kind",
            field=models.CharField(
                choices=[("sticker", "Sticker"), ("emoji", "Emoji")],
                default="emoji",
                max_length=10,
            ),
        ),
        migrations.RunPython(stickers_to_emoji, migrations.RunPython.noop),
    ]
