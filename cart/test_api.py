"""Test untuk REST API Cart (/api/v1/cart/)."""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from cart import catalog
from cart.models import CartItem, Rental
from catalog.models import Product

CART_URL = "/api/v1/cart/"
ITEMS_URL = "/api/v1/cart/items/"
SELECT_STORE_URL = "/api/v1/cart/select-store/"


def make_user(username, role="buyer"):
    user = get_user_model().objects.create_user(username=username, password="test-password")
    user.profile.role = role
    user.profile.save()
    return user


def make_product(name="API item", seller=None):
    return Product.objects.create(
        name=name,
        seller=seller,
        description="Test product",
        image="https://example.test/item.jpg",
        price=Decimal("25000.000"),
        category="women_clothing",
        size="M",
    )

class CartApiTests(APITestCase):
    def setUp(self):
        self.buyer = make_user("api-buyer")
        self.token = Token.objects.create(user=self.buyer)
        self.product = make_product()

    def auth(self, token=None):
        key = token.key if token else self.token.key
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {key}")

    def add(self, product, days=1):
        return self.client.post(ITEMS_URL, {"product_id": str(product.pk), "days": days}, format="json")

    # ---------- akses ----------
    def test_unauthenticated_request_is_rejected(self):
        response = self.client.get(CART_URL)
        self.assertIn(response.status_code, (401, 403))

    def test_seller_cannot_access_cart_api(self):
        seller = make_user("api-seller", role="seller")
        token = Token.objects.create(user=seller)
        self.auth(token=token)
        response = self.client.get(CART_URL)
        self.assertEqual(response.status_code, 403)

    # ---------- GET ----------
    def test_get_empty_cart(self):
        self.auth()
        response = self.client.get(CART_URL)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["cart"]["item_count"], 0)

    # ---------- POST items ----------
    def test_add_product_persists_and_returns_cart(self):
        self.auth()
        response = self.add(self.product, days=3)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["cart"]["item_count"], 1)
        self.assertEqual(CartItem.objects.get(cart__user=self.buyer, product=self.product).days, 3)

    def test_add_with_invalid_days_returns_400(self):
        self.auth()
        response = self.add(self.product, days=0)
        self.assertEqual(response.status_code, 400)

    def test_add_unknown_product_returns_400(self):
        self.auth()
        response = self.client.post(ITEMS_URL, {"product_id": "00000000-0000-0000-0000-000000000000"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["ok"], False)

    def test_add_pending_rental_product_returns_400(self):
        Rental.objects.create(
            buyer=make_user("api-holder"), product_uuid=self.product.pk,
            product_name=self.product.name, image="", store_slug="s", store_name="S",
            price_per_day=25000, days=1, total=25000,
        )
        self.auth()
        self.assertEqual(self.add(self.product).status_code, 400)

    # ---------- PATCH items ----------
    def test_patch_days_updates_database(self):
        self.auth()
        self.add(self.product, days=1)
        response = self.client.patch(f"{ITEMS_URL}{self.product.pk}/", {"days": 5}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(CartItem.objects.get(cart__user=self.buyer, product=self.product).days, 5)

    def test_patch_selected_updates_selected_count(self):
        self.auth()
        self.add(self.product)
        response = self.client.patch(f"{ITEMS_URL}{self.product.pk}/", {"selected": True}, format="json")
        self.assertEqual(response.json()["cart"]["selected_count"], 1)

    def test_patch_without_fields_returns_400(self):
        self.auth()
        self.add(self.product)
        response = self.client.patch(f"{ITEMS_URL}{self.product.pk}/", {}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_patch_product_not_in_cart_returns_400(self):
        self.auth()
        response = self.client.patch(f"{ITEMS_URL}{self.product.pk}/", {"days": 2}, format="json")
        self.assertEqual(response.status_code, 400)

    # ---------- DELETE items ----------
    def test_delete_removes_item(self):
        self.auth()
        self.add(self.product)
        response = self.client.delete(f"{ITEMS_URL}{self.product.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(CartItem.objects.filter(cart__user=self.buyer, product=self.product).exists())

    def test_delete_product_not_in_cart_returns_400(self):
        self.auth()
        response = self.client.delete(f"{ITEMS_URL}{self.product.pk}/")
        self.assertEqual(response.status_code, 400)

    # ---------- select store ----------
    def test_select_store_selects_all_items_from_that_store(self):
        self.auth()
        self.add(self.product)
        store = catalog.get_product(self.product.pk)["store"]
        response = self.client.post(SELECT_STORE_URL, {"store": store, "selected": True}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["cart"]["selected_count"], 1)

    def test_select_unknown_store_returns_400(self):
        self.auth()
        self.add(self.product)
        response = self.client.post(SELECT_STORE_URL, {"store": "toko-tidak-ada", "selected": True}, format="json")
        self.assertEqual(response.status_code, 400)

class CartApiDevFlagTests(APITestCase):
    """Memastikan pembatasan seller bisa dimatikan dan dihidupkan lagi."""

    def setUp(self):
        self.seller = make_user("dev-seller", role="seller")
        self.token = Token.objects.create(user=self.seller)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

    @override_settings(CART_RESTRICT_SELLERS=False)
    def test_seller_allowed_when_restriction_disabled(self):
        response = self.client.get(CART_URL)
        self.assertEqual(response.status_code, 200)

    @override_settings(CART_RESTRICT_SELLERS=True)
    def test_seller_blocked_when_restriction_enabled(self):
        response = self.client.get(CART_URL)
        self.assertEqual(response.status_code, 403)

class CartApiDevAutoLoginTests(APITestCase):
    """DEV ONLY: akses cart tanpa token saat DEBUG=True dan CART_DEV_AUTO_USERNAME diisi."""

    def setUp(self):
        self.buyer = make_user("dev-auto-buyer")

    @override_settings(DEBUG=True, CART_DEV_AUTO_USERNAME="dev-auto-buyer")
    def test_request_without_token_uses_dev_user(self):
        response = self.client.get(CART_URL)
        self.assertEqual(response.status_code, 200)

    @override_settings(DEBUG=False, CART_DEV_AUTO_USERNAME="dev-auto-buyer")
    def test_request_without_token_rejected_when_debug_off(self):
        response = self.client.get(CART_URL)
        self.assertEqual(response.status_code, 401)

    @override_settings(DEBUG=True, CART_DEV_AUTO_USERNAME="")
    def test_default_dev_username_used_when_setting_empty(self):
        response = self.client.get(CART_URL)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(get_user_model().objects.filter(username="dev_buyer").exists())


CHECKOUT_URL = "/api/v1/cart/checkout/"

def make_checkout_user(username):
    user = get_user_model().objects.create_user(
        username=username, password="test-password", first_name="Test", last_name="Buyer",
    )
    user.profile.role = "buyer"
    user.profile.phone_number = "081234567890"
    user.profile.city = "Depok"
    user.profile.save()
    return user


class CartCheckoutApiTests(APITestCase):
    def setUp(self):
        self.buyer = make_checkout_user("checkout-buyer")
        self.token = Token.objects.create(user=self.buyer)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")
        self.product = make_product(name="Checkout item")
        self.client.post(ITEMS_URL, {"product_id": str(self.product.pk), "days": 2}, format="json")
        self.client.patch(f"{ITEMS_URL}{self.product.pk}/", {"selected": True}, format="json")
        self.slug = self.client.get(CHECKOUT_URL).json()["checkout"]["stores"][0]["slug"]

    def payload(self, payment="qris", shipping="pickup"):
        return {"shipping": {self.slug: shipping}, "payment": payment}

    def test_get_checkout_returns_selected_items_and_profile(self):
        response = self.client.get(CHECKOUT_URL)
        self.assertEqual(response.status_code, 200)
        checkout = response.json()["checkout"]
        self.assertEqual(checkout["selected_count"], 1)
        self.assertTrue(checkout["profile_complete"])
        self.assertEqual(checkout["shipping_options"], ["pickup", "delivery"])

    def test_post_creates_pending_rental_and_clears_selected_items(self):
        response = self.client.post(CHECKOUT_URL, self.payload(), format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(response.json()["rentals"]), 1)
        self.assertEqual(Rental.objects.filter(buyer=self.buyer, status=Rental.STATUS_PENDING).count(), 1)
        self.assertFalse(CartItem.objects.filter(cart__user=self.buyer).exists())

    def test_repeated_post_does_not_create_duplicate_rental(self):
        self.client.post(CHECKOUT_URL, self.payload(), format="json")
        response = self.client.post(CHECKOUT_URL, self.payload(), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Rental.objects.filter(buyer=self.buyer).count(), 1)

    def test_missing_shipping_returns_400(self):
        response = self.client.post(CHECKOUT_URL, {"shipping": {}, "payment": "qris"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Rental.objects.filter(buyer=self.buyer).count(), 0)

    def test_invalid_payment_returns_400(self):
        response = self.client.post(CHECKOUT_URL, self.payload(payment="cod"), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Rental.objects.filter(buyer=self.buyer).count(), 0)

    def test_incomplete_profile_blocks_checkout(self):
        self.buyer.profile.city = ""
        self.buyer.profile.save()
        response = self.client.post(CHECKOUT_URL, self.payload(), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("complete your profile", response.json()["errors"][0])
        self.assertEqual(Rental.objects.filter(buyer=self.buyer).count(), 0)

    def test_product_rented_by_someone_else_returns_409_and_keeps_cart(self):
        Rental.objects.create(
            buyer=make_user("other-holder"), product_uuid=self.product.pk,
            product_name=self.product.name, image="", store_slug="s", store_name="S",
            price_per_day=25000, days=1, total=25000,
        )
        response = self.client.post(CHECKOUT_URL, self.payload(), format="json")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(Rental.objects.filter(buyer=self.buyer).count(), 0)
        self.assertTrue(CartItem.objects.filter(cart__user=self.buyer, product=self.product).exists())



class CartApiDevPlaceholderTests(APITestCase):
    """DEV ONLY: cart akun dev berisi produk dummy dari Catalog yang sudah ada."""

    @override_settings(DEBUG=True, CART_DEV_AUTO_USERNAME="")
    def test_placeholder_uses_existing_catalog_product_without_creating_new_one(self):
        product = make_product(name="Catalog Dummy")
        before = Product.objects.count()

        response = self.client.get(CART_URL)

        self.assertEqual(response.json()["cart"]["item_count"], 1)
        self.assertEqual(Product.objects.count(), before)
        self.assertTrue(CartItem.objects.filter(product=product).exists())

    @override_settings(DEBUG=True, CART_DEV_AUTO_USERNAME="")
    def test_placeholder_is_not_added_twice(self):
        make_product(name="Catalog Dummy")
        self.client.get(CART_URL)
        response = self.client.get(CART_URL)
        self.assertEqual(response.json()["cart"]["item_count"], 1)

    @override_settings(DEBUG=True, CART_DEV_AUTO_USERNAME="")
    def test_placeholder_skips_product_being_rented(self):
        product = make_product(name="Rented dummy")
        Rental.objects.create(
            buyer=make_user("holder-dev"), product_uuid=product.pk,
            product_name=product.name, image="", store_slug="s", store_name="S",
            price_per_day=25000, days=1, total=25000,
        )
        response = self.client.get(CART_URL)
        self.assertEqual(response.json()["cart"]["item_count"], 0)

    @override_settings(DEBUG=True, CART_DEV_AUTO_USERNAME="")
    def test_dev_profile_is_john_doe(self):
        self.client.get(CART_URL)
        dev = get_user_model().objects.get(username="dev_buyer")
        self.assertEqual(dev.get_full_name(), "John Doe")
        self.assertEqual(dev.profile.phone_number, "+6281234437700")
        self.assertEqual(dev.profile.city, "Depok")