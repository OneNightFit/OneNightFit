"""Test untuk REST API Cart (/api/v1/cart/)."""
from decimal import Decimal

from django.contrib.auth import get_user_model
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