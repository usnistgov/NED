from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('ned_app', '0047_test_order_required_with_several_tests'),
    ]

    operations = [
        # Help text only; no schema change. The tag conventions are documented
        # in the README and data dictionary, and nothing enforces them.
        migrations.AlterField(
            model_name='fragilitymodel',
            name='comp_detail',
            field=models.CharField(
                blank=True,
                help_text='Classification or short description of the component attachment detailing. Reuse an existing tag where one fits. Levels run from general to specific, separated by \' - \', and each starts with a capital letter (README, "Tag Conventions").',
                max_length=100,
                verbose_name='component detail tag',
            ),
        ),
        migrations.AlterField(
            model_name='fragilitymodel',
            name='material',
            field=models.CharField(
                blank=True,
                help_text='Classification or short description of the component material (if applicable). Reuse an existing tag where one fits. Levels run from general to specific, separated by \' - \', and each starts with a capital letter (README, "Tag Conventions").',
                max_length=100,
                verbose_name='material classification tag',
            ),
        ),
        migrations.AlterField(
            model_name='fragilitymodel',
            name='size_class',
            field=models.CharField(
                blank=True,
                help_text='Classification or short description of the general size of this particular component compared to others of the same type (if applicable). The measured dimensions of one specimen go in the component description. Reuse an existing tag where one fits. Levels run from general to specific, separated by \' - \', and each starts with a capital letter (README, "Tag Conventions").',
                max_length=100,
                verbose_name='size classification tag',
            ),
        ),
        migrations.AlterField(
            model_name='specimen',
            name='comp_detail',
            field=models.CharField(
                blank=True,
                help_text='Classification or short description of the component attachment detailing. Reuse an existing tag where one fits. Levels run from general to specific, separated by \' - \', and each starts with a capital letter (README, "Tag Conventions").',
                max_length=100,
                verbose_name='component detail tag',
            ),
        ),
        migrations.AlterField(
            model_name='specimen',
            name='governing_design_standard',
            field=models.CharField(
                blank=True,
                help_text='Standard(s) governing the design of the specimen, if applicable: the designation as published, with the edition year in parentheses when the designation has no edition suffix of its own, and several standards separated by \'; \' (README, "Tag Conventions").',
                max_length=255,
                verbose_name='governing design standard',
            ),
        ),
        migrations.AlterField(
            model_name='specimen',
            name='material',
            field=models.CharField(
                blank=True,
                help_text='Classification or short description of the component material (if applicable). Reuse an existing tag where one fits. Levels run from general to specific, separated by \' - \', and each starts with a capital letter (README, "Tag Conventions").',
                max_length=100,
                verbose_name='material classification tag',
            ),
        ),
        migrations.AlterField(
            model_name='specimen',
            name='size_class',
            field=models.CharField(
                blank=True,
                help_text='Classification or short description of the general size of this particular component compared to others of the same type (if applicable). The measured dimensions of one specimen go in the component description. Reuse an existing tag where one fits. Levels run from general to specific, separated by \' - \', and each starts with a capital letter (README, "Tag Conventions").',
                max_length=100,
                verbose_name='size classification tag',
            ),
        ),
    ]
