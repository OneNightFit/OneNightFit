from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("inspo", "0009_post_products"),
    ]

    operations = [
        migrations.AlterField(
            model_name="post",
            name="image",
            field=models.ImageField(blank=True, upload_to="inspo/media/"),
        ),
    ]
