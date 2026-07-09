import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('store', '0013_tryonrequest'),
    ]

    operations = [
        migrations.CreateModel(
            name='MannequinTryOn',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('mannequin', models.CharField(max_length=32)),
                ('result_image', models.ImageField(blank=True, upload_to='tryon/mannequin/%Y/%m/%d')),
                ('status', models.CharField(choices=[('pending', 'Pending'), ('done', 'Done'), ('failed', 'Failed')], default='pending', max_length=10)),
                ('backend', models.CharField(blank=True, help_text='Engine used (mock/replicate/fashn)', max_length=20)),
                ('error', models.TextField(blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('product', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='mannequin_tryons', to='store.product')),
            ],
            options={
                'verbose_name': 'Mannequin Try-On',
                'verbose_name_plural': 'Mannequin Try-Ons',
                'ordering': ['-updated_at'],
                'unique_together': {('product', 'mannequin')},
            },
        ),
    ]
