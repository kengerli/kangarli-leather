from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('store', '0014_mannequintryon'),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='artisan',
            options={
                'ordering': ['display_order', 'name'],
                'verbose_name': 'Artisan',
                'verbose_name_plural': 'Artisans',
            },
        ),
        migrations.AddField(
            model_name='artisan',
            name='title',
            field=models.CharField(
                blank=True,
                default='',
                help_text="Short signature line, e.g. 'The Jeweller of Exotic Skins'.",
                max_length=120,
                verbose_name='Title / Tagline',
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='artisan',
            name='image',
            field=models.ImageField(
                blank=True,
                default='',
                help_text='Optional. Shown on the Maison page; a monogram is used as fallback.',
                upload_to='artisans/%Y/%m/%d',
                verbose_name='Portrait / Logo',
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='artisan',
            name='slug',
            field=models.SlugField(
                blank=True,
                default='',
                help_text='Auto-generated from the name; used as the Maison page anchor.',
                max_length=160,
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='artisan',
            name='is_partner',
            field=models.BooleanField(
                default=False,
                help_text="Tick for external partner brands (e.g. Hettabretz). They are shown "
                          "under 'Curated Partners', separately from in-house masters.",
                verbose_name='Curated Partner',
            ),
        ),
        migrations.AddField(
            model_name='artisan',
            name='display_order',
            field=models.PositiveIntegerField(
                default=0,
                help_text='Lower numbers appear first.',
                verbose_name='Display order',
            ),
        ),
    ]
