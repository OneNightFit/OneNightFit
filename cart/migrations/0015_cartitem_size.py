from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("cart", "0014_remove_dev_cart_dummy_items"),
    ]

    operations = [
        migrations.AddField(
            model_name="cartitem",
            name="size",
            field=models.CharField(blank=True, default="", max_length=2),
        ),
    ]
