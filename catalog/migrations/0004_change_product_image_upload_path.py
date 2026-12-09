from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0003_alter_product_price"),
    ]

    operations = [
        migrations.AlterField(
            model_name="product",
            name="image_file",
            field=models.ImageField(blank=True, upload_to="catalog/media/"),
        ),
    ]
