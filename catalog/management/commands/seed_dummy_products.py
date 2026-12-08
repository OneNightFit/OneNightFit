"""Mengisi katalog dengan produk dummy sebagai placeholder pengembangan.

Jalankan: python manage.py seed_dummy_products
Aman dijalankan berulang: produk dengan nama dan seller yang sama akan diperbarui.
"""
from decimal import Decimal
from cart import services, storage

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from catalog.models import Product

DUMMY_SELLER_USERNAME = "dummy_seller"
DEV_BUYER_USERNAME = "dev_buyer"

DUMMY_PRODUCTS = [
    {
        "name": "Midnight Muse",
        "description": "Gaun hitam elegan untuk acara malam.",
        "category": "women_clothing",
        "size": "M",
        "price": Decimal("285000"),
        "image": "https://images.unsplash.com/photo-1595777457583-95e059d581b8?auto=format&fit=crop&w=800&q=85",
    },
    {
        "name": "Satin Heels",
        "description": "Heels satin dengan desain simpel dan anggun.",
        "category": "women_clothing",
        "size": "M",
        "price": Decimal("175000"),
        "image": "https://images.unsplash.com/photo-1543163521-1bf539c55dd2?auto=format&fit=crop&w=800&q=85",
    },
    {
        "name": "Velvet Evening Bag",
        "description": "Tas kecil berbahan velvet untuk melengkapi penampilan pesta.",
        "category": "women_clothing",
        "size": "S",
        "price": Decimal("145000"),
        "image": "https://images.unsplash.com/photo-1548036328-c9fa89d128fa?auto=format&fit=crop&w=800&q=85",
    },
    {
        "name": "Pearl Drops",
        "description": "Anting mutiara ringan dengan aksen klasik.",
        "category": "jewelery",
        "size": "S",
        "price": Decimal("95000"),
        "image": "https://images.unsplash.com/photo-1535632066927-ab7c9ab60908?auto=format&fit=crop&w=800&q=85",
    },
    {
        "name": "The Afterglow",
        "description": "Gaun pesta dengan potongan modern dan warna lembut.",
        "category": "women_clothing",
        "size": "L",
        "price": Decimal("320000"),
        "image": "https://images.unsplash.com/photo-1539109136881-3be0616acf4b?auto=format&fit=crop&w=800&q=85",
    },
    {
        "name": "Starlight Pumps",
        "description": "Pumps nyaman dengan tampilan berkilau untuk acara spesial.",
        "category": "women_clothing",
        "size": "M",
        "price": Decimal("195000"),
        "image": "https://images.unsplash.com/photo-1560343090-f0409e92791a?auto=format&fit=crop&w=800&q=85",
    },
]


class Command(BaseCommand):
    help = "Mengisi katalog dengan produk dummy untuk placeholder pengembangan."

    def handle(self, *args, **options):
        User = get_user_model()
        buyer, buyer_created = User.objects.get_or_create(
            username=DEV_BUYER_USERNAME,
            defaults={"first_name": "Dev Buyer"},
        )
        if buyer_created:
            buyer.set_unusable_password()
            buyer.save()
        buyer.profile.role = "buyer"
        buyer.profile.save()

        seller, created = User.objects.get_or_create(
            username=DUMMY_SELLER_USERNAME,
            defaults={"first_name": "Dummy Seller"},
        )
        if created:
            seller.set_unusable_password()
            seller.save()
        seller.profile.role = "seller"
        seller.profile.save()

        for data in DUMMY_PRODUCTS:
            Product.objects.update_or_create(
                name=data["name"],
                seller=seller,
                defaults={
                    "description": data["description"],
                    "category": data["category"],
                    "size": data["size"],
                    "price": data["price"],
                    "image": data["image"],
                },
            )

        self.stdout.write(self.style.SUCCESS(f"{len(DUMMY_PRODUCTS)} produk dummy siap."))
                # Isi keranjang dev_buyer dengan dua produk dummy pertama.
        # add_item memperbarui durasi jika produk sudah ada, jadi aman dijalankan ulang.
        state = storage.load_state(buyer)
        for product in Product.objects.filter(seller=seller)[:2]:
            services.add_item(state, product.pk, 1)
        storage.save_state(buyer, state)
        self.stdout.write(self.style.SUCCESS("Keranjang dev_buyer sudah berisi produk dummy."))