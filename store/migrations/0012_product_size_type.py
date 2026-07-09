from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('store', '0011_product_is_engravable'),
    ]

    operations = [
        migrations.AddField(
            model_name='product',
            name='size_type',
            field=models.CharField(
                choices=[
                    ('auto', 'Auto (from category)'),
                    ('standard', 'Standard'),
                    ('clothing', 'Clothing'),
                    ('jacket', 'Jacket'),
                    ('shoes', 'Shoes'),
                    ('ring', 'Ring'),
                    ('belt', 'Belt'),
                    ('hat', 'Hat'),
                ],
                default='auto',
                help_text='Sizes are auto-created from this on save. "Auto" reads the category.',
                max_length=20,
                verbose_name='Size type',
            ),
        ),
    ]
