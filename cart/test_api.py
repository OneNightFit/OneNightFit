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



class CartRecommendationTests(APITestCase):
    """Rekomendasi acak dari Catalog: tersedia dan belum ada di cart."""

    def setUp(self):
        self.buyer = make_user("rec-buyer")
        self.token = Token.objects.create(user=self.buyer)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")
        self.in_cart = make_product(name="In cart")
        self.rented = make_product(name="Rented")
        for i in range(3):
            make_product(name=f"Other {i}")
        Rental.objects.create(
            buyer=make_user("rec-holder"), product_uuid=self.rented.pk,
            product_name=self.rented.name, image="", store_slug="s", store_name="S",
            price_per_day=25000, days=1, total=25000,
        )
        self.client.post(ITEMS_URL, {"product_id": str(self.in_cart.pk), "days": 1}, format="json")

    def test_recommendations_exclude_cart_items_and_rented_products(self):
        ids = [r["id"] for r in self.client.get(CART_URL).json()["cart"]["recommendations"]]
        self.assertNotIn(str(self.in_cart.pk), ids)
        self.assertNotIn(str(self.rented.pk), ids)
        self.assertLessEqual(len(ids), 4)

    def test_recommendations_included_after_cart_action(self):
        response = self.client.patch(f"{ITEMS_URL}{self.in_cart.pk}/", {"days": 2}, format="json")
        self.assertIn("recommendations", response.json()["cart"])



class RentalActionApiTests(APITestCase):
    """Approve dan return rental lewat API, sesuai role yang login."""

    def setUp(self):
        self.seller = make_user("act-seller", role="seller")
        self.buyer = make_user("act-buyer")
        self.other_seller = make_user("act-other", role="seller")
        self.product = make_product(name="Rental item", seller=self.seller)
        self.rental = self.make_rental(Rental.STATUS_PENDING)

    def make_rental(self, status_value):
        return Rental.objects.create(
            buyer=self.buyer, seller=self.seller, product_uuid=self.product.pk,
            product_name=self.product.name, image="", store_slug="s", store_name="S",
            price_per_day=25000, days=1, total=25000, status=status_value,
        )

    def auth(self, user):
        token, _ = Token.objects.get_or_create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

    def approve_url(self, rental):
        return f"/api/v1/cart/rentals/{rental.pk}/approve/"

    def return_url(self, rental):
        return f"/api/v1/cart/rentals/{rental.pk}/return/"

    def test_seller_approves_pending_rental(self):
        self.auth(self.seller)
        response = self.client.post(self.approve_url(self.rental))
        self.assertEqual(response.status_code, 200)
        self.rental.refresh_from_db()
        self.assertEqual(self.rental.status, Rental.STATUS_APPROVED)

    def test_buyer_cannot_approve(self):
        self.auth(self.buyer)
        response = self.client.post(self.approve_url(self.rental))
        self.assertEqual(response.status_code, 403)

    def test_other_seller_cannot_approve_rental_of_another_seller(self):
        self.auth(self.other_seller)
        response = self.client.post(self.approve_url(self.rental))
        self.assertEqual(response.status_code, 404)

    def test_approving_non_pending_rental_returns_400(self):
        self.rental.status = Rental.STATUS_APPROVED
        self.rental.save(update_fields=["status"])
        self.auth(self.seller)
        response = self.client.post(self.approve_url(self.rental))
        self.assertEqual(response.status_code, 400)

    def test_buyer_returns_approved_rental(self):
        self.rental.status = Rental.STATUS_APPROVED
        self.rental.save(update_fields=["status"])
        self.auth(self.buyer)
        response = self.client.post(self.return_url(self.rental))
        self.assertEqual(response.status_code, 200)
        self.rental.refresh_from_db()
        self.assertEqual(self.rental.status, Rental.STATUS_RETURNED)

    def test_seller_returns_approved_rental(self):
        self.rental.status = Rental.STATUS_APPROVED
        self.rental.save(update_fields=["status"])
        self.auth(self.seller)
        response = self.client.post(self.return_url(self.rental))
        self.assertEqual(response.status_code, 200)
        self.rental.refresh_from_db()
        self.assertEqual(self.rental.status, Rental.STATUS_RETURNED)

    def test_returning_pending_rental_returns_400(self):
        self.auth(self.buyer)
        response = self.client.post(self.return_url(self.rental))
        self.assertEqual(response.status_code, 400)

    def test_outsider_cannot_return_rental(self):
        self.rental.status = Rental.STATUS_APPROVED
        self.rental.save(update_fields=["status"])
        self.auth(self.other_seller)
        response = self.client.post(self.return_url(self.rental))
        self.assertEqual(response.status_code, 403)



class RentalReadApiTests(APITestCase):
    """Riwayat rental dan laporan seller, sesuai role yang login."""

    def setUp(self):
        self.seller = make_user("read-seller", role="seller")
        self.buyer = make_user("read-buyer")
        self.other_seller = make_user("read-other", role="seller")
        self.product = make_product(name="Read item", seller=self.seller)
        self.rental = Rental.objects.create(
            buyer=self.buyer, seller=self.seller, product_uuid=self.product.pk,
            product_name=self.product.name, image="https://example.test/read.jpg", store_slug="s", store_name="S",
            price_per_day=25000, days=1, total=25000,
        )

    def auth(self, user):
        token, _ = Token.objects.get_or_create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

    def test_buyer_sees_own_rentals(self):
        self.auth(self.buyer)
        body = self.client.get("/api/v1/cart/rentals/").json()
        self.assertEqual(body["role"], "buyer")
        self.assertEqual([r["id"] for r in body["rentals"]], [self.rental.pk])
        self.assertNotIn("renter_name", body["rentals"][0])

    def test_seller_sees_rentals_of_own_products_with_renter_name(self):
        self.auth(self.seller)
        body = self.client.get("/api/v1/cart/rentals/").json()
        self.assertEqual(body["role"], "seller")
        self.assertEqual([r["id"] for r in body["rentals"]], [self.rental.pk])
        self.assertEqual(body["rentals"][0]["renter_name"], self.buyer.username)

    def test_other_seller_sees_no_rentals_of_another_seller(self):
        self.auth(self.other_seller)
        body = self.client.get("/api/v1/cart/rentals/").json()
        self.assertEqual(body["rentals"], [])

    def test_report_is_forbidden_for_buyer(self):
        self.auth(self.buyer)
        self.assertEqual(self.client.get("/api/v1/cart/rentals/report/").status_code, 403)

    def test_report_earnings_count_only_after_approval(self):
        self.auth(self.seller)
        pending = self.client.get("/api/v1/cart/rentals/report/").json()["report"]
        self.assertEqual(pending["total_earnings"], 0)
        self.assertEqual(pending["total_rentals"], 0)

        self.rental.status = Rental.STATUS_APPROVED
        self.rental.save(update_fields=["status"])
        approved = self.client.get("/api/v1/cart/rentals/report/").json()["report"]
        self.assertEqual(approved["total_earnings"], 25000)
        self.assertEqual(approved["total_rentals"], 1)
        self.assertEqual(approved["active_rentals"], 1)



class CatalogVisibilityTests(APITestCase):
    """Produk pending tetap tampil di katalog tetapi tidak bisa dipesan; approved disembunyikan."""

    def setUp(self):
        self.buyer = make_user("vis-buyer")
        self.holder = make_user("vis-holder")
        self.product = make_product(name="Visibility item")
        self.token = Token.objects.create(user=self.buyer)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

    def make_rental(self, status_value):
        return Rental.objects.create(
            buyer=self.holder, product_uuid=self.product.pk, product_name=self.product.name,
            image="", store_slug="s", store_name="S", price_per_day=25000, days=1, total=25000,
            status=status_value,
        )

    def test_pending_product_stays_visible_in_catalog(self):
        self.make_rental(Rental.STATUS_PENDING)
        self.assertNotIn(self.product.pk, catalog.unavailable_product_ids())

    def test_pending_product_cannot_be_ordered(self):
        self.make_rental(Rental.STATUS_PENDING)
        self.assertFalse(catalog.get_product(self.product.pk)["available"])
        response = self.client.post(ITEMS_URL, {"product_id": str(self.product.pk), "days": 1}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_approved_product_hidden_from_catalog(self):
        self.make_rental(Rental.STATUS_APPROVED)
        self.assertIn(self.product.pk, catalog.unavailable_product_ids())

    def test_returned_product_visible_and_orderable_again(self):
        self.make_rental(Rental.STATUS_RETURNED)
        self.assertNotIn(self.product.pk, catalog.unavailable_product_ids())
        self.assertTrue(catalog.get_product(self.product.pk)["available"])



class CartDefaultSelectionTests(APITestCase):
    """Cart awal kosong dan item baru belum terpilih."""

    def setUp(self):
        self.buyer = make_user("default-buyer")
        self.token = Token.objects.create(user=self.buyer)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

    def test_new_cart_is_empty(self):
        self.assertEqual(self.client.get(CART_URL).json()["cart"]["item_count"], 0)

    def test_new_item_is_not_selected_by_default(self):
        product = make_product(name="Default item")
        response = self.client.post(ITEMS_URL, {"product_id": str(product.pk), "days": 1}, format="json")
        self.assertEqual(response.json()["cart"]["selected_count"], 0)