from django.db import migrations


def remove_dev_cart_items(apps, schema_editor):
    User = apps.get_model("auth", "User")
    CartItem = apps.get_model("cart", "CartItem")

    user = User.objects.filter(username="dev_buyer").first()
    if user is None:
        return

    CartItem.objects.filter(
        cart__user=user,
        product__isnull=False,
    ).delete()


def reverse_remove_dev_cart_items(apps, schema_editor):
    # Dummy cart products are intentionally not recreated.
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("cart", "0013_remove_rental_unique_buyer_product_rental_per_day"),
    ]

    operations = [
        migrations.RunPython(remove_dev_cart_items, reverse_remove_dev_cart_items),
    ]
