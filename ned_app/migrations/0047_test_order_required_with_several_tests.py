from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('ned_app', '0046_observation_drop_moved_fields'),
    ]

    operations = [
        # Help text only; no schema change. The rule spans rows, so it is
        # enforced by json_guards.missing_order_problems and import_observation.
        migrations.AlterField(
            model_name='test',
            name='test_order',
            field=models.PositiveIntegerField(
                blank=True,
                help_text="The test's place in the specimen's test order, as the reference numbers it. Required when the specimen has more than one test; otherwise blank if not recorded.",
                null=True,
                verbose_name='test order',
            ),
        ),
    ]
