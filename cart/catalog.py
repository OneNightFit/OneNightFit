"""Adapter data produk Catalog untuk Cart dan Checkout."""

import random

from catalog.models import Product
from .models import Rental, local_rental_date

# Nama toko dummy karena API tidak menyediakan data toko
STORES = {
    "pebepuy67": "Pebepuy67",
    "safitrisda": "SafitriSDA",
    "rentabyrina": "RentaByRina",
    "kayacloset": "KayaCloset",
}

SIZES = ["S", "M", "L", "XL"]
LOCATIONS = ["Kutek", "Depok", "Jakarta", "Kukel", "Barel"]

def daily_rent(price):
    """Harga sewa harian mengikuti harga di Catalog apa adanya, dibulatkan ke rupiah utuh."""
    return int(round(float(price)))


def _rented_product_ids(statuses, product_ids=None):
    rentals = Rental.objects.filter(status__in=statuses)
    if product_ids is not None:
        rentals = rentals.filter(product_uuid__in=product_ids)
    return set(rentals.values_list("product_uuid", flat=True))


def unavailable_product_ids(product_ids=None):
    """Produk yang DISEMBUNYIKAN dari katalog: hanya saat sedang disewa (approved).
    Produk pending tetap tampil di katalog, tetapi tidak bisa dipesan (lihat unorderable_product_ids).
    Nama dipertahankan karena catalog memanggil fungsi ini untuk menyaring daftar."""
    return _rented_product_ids((Rental.STATUS_APPROVED,), product_ids)


def unorderable_product_ids(product_ids=None):
    """Produk yang TIDAK BISA DIPESAN: menunggu persetujuan (pending) atau sedang disewa (approved)."""
    return _rented_product_ids((Rental.STATUS_PENDING, Rental.STATUS_APPROVED), product_ids)


def to_product(product, unavailable_ids=None):
    """Membentuk data tampilan dengan ID tetap UUID dari Catalog Product."""
    if unavailable_ids is None:
        unavailable_ids = unorderable_product_ids([product.pk])
    rng = random.Random(str(product.pk))
    seller = product.seller
    shop_name = ""
    if seller is not None:
        shop_name = (getattr(getattr(seller, "profile", None), "shop_name", "") or "").strip()

    if shop_name:
        store = f"seller-{seller.pk}"
        store_name = shop_name
    else:
        store = rng.choice(list(STORES))
        store_name = STORES[store]

    return {
        "id": product.pk,
        "name": product.name,
        "store": store,
        "store_name": store_name,
        "price": daily_rent(product.price),
        "size": product.size,
        "image": product.image or "",
        "seller_id": product.seller_id,
        "available": product.pk not in unavailable_ids,
        "rating": round(rng.uniform(4.0, 5.0), 1),
        "reviews": rng.randint(5, 150),
        "location": rng.choice(LOCATIONS),
    }


def has_products():
    return Product.objects.exclude(pk__in=unorderable_product_ids()).exists()


def get_product(product_id):
    product = Product.objects.filter(pk=product_id).first()
    if not product:
        return None
    return to_product(product, unorderable_product_ids([product.pk]))


def get_products(ids):
    ids = list(ids)
    if not ids:
        return {}
    unavailable = unorderable_product_ids(ids)
    return {p.pk: to_product(p, unavailable) for p in Product.objects.filter(pk__in=ids)}


def default_cart_products(limit=4):
    unavailable = unorderable_product_ids()
    return [to_product(p, unavailable) for p in Product.objects.exclude(pk__in=unavailable).order_by("name")[:limit]]


def recommended_products(exclude_ids=(), limit=5):
    unavailable = unorderable_product_ids()
    products = list(Product.objects.exclude(pk__in=[*exclude_ids, *unavailable]))
    random.shuffle(products)
    return [to_product(p, unavailable) for p in products[:limit]]
