from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('store', '0016_seed_artisan_storytelling'),
    ]

    operations = [
        migrations.AlterField(
            model_name='artisan',
            name='slug',
            field=models.SlugField(
                blank=True,
                help_text='Auto-generated from the name; used as the Maison page anchor.',
                max_length=160,
                unique=True,
            ),
        ),
    ]
