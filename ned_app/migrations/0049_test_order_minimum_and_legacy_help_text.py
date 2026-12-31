import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('ned_app', '0048_tag_convention_help_text'),
    ]

    operations = [
        # No schema change: the validator and the help text act in Python only.
        migrations.AlterField(
            model_name='observation',
            name='legacy_ds_rank',
            field=models.IntegerField(
                blank=True,
                help_text='Deprecated; the label now sets the order. Integer rank ordering this observed damage with other damage observed in the same specimen.',
                null=True,
                verbose_name='damage state rank',
            ),
        ),
        migrations.AlterField(
            model_name='observation',
            name='legacy_prior_damage',
            field=models.TextField(
                blank=True,
                help_text="Deprecated; new data goes in the test's prior_damage. Description of any prior damage that was noted during a previous test of this specimen. Should also describe if and how the specimen was repaired prior to this test. Empty if no prior damage was noted.",
                verbose_name='prior damage',
            ),
        ),
        migrations.AlterField(
            model_name='observation',
            name='legacy_prior_damage_repaired',
            field=models.TextField(
                blank=True,
                help_text="Deprecated; new data goes in the test's prior_damage_repaired. TRUE if prior damage was noted and repaired prior to this test. FALSE if prior damage was noted and not repaired. Or, a general description of the previous damage that was repaired.",
                max_length=255,
                verbose_name='is prior damage repaired',
            ),
        ),
        migrations.AlterField(
            model_name='test',
            name='test_order',
            field=models.PositiveIntegerField(
                blank=True,
                help_text="The test's place in the specimen's test order, as the reference numbers it. Required when the specimen has more than one test; otherwise blank if not recorded.",
                null=True,
                validators=[django.core.validators.MinValueValidator(1)],
                verbose_name='test order',
            ),
        ),
    ]
