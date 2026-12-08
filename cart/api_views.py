from rest_framework import serializers, status
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from . import services, storage


class CartAddSerializer(serializers.Serializer):
    product_id = serializers.UUIDField()
    days = serializers.IntegerField(required=False, default=1, min_value=1, max_value=30)


@api_view(["POST"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticated])
def cart_add(request):
    """Add an available catalog product to the signed-in buyer's cart."""
    if getattr(getattr(request.user, "profile", None), "is_seller", False):
        return Response(
            {"detail": "Cart is not available to sellers."},
            status=status.HTTP_403_FORBIDDEN,
        )

    serializer = CartAddSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    state = storage.load_state(request.user)
    try:
        services.add_item(
            state,
            serializer.validated_data["product_id"],
            serializer.validated_data["days"],
            False,
        )
    except services.CartError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    storage.save_state(request.user, state)
    return Response({"ok": True, "cart": services.build_cart(state)})
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services, storage
from .api_permissions import IsBuyer
from .serializers import AddItemSerializer, SelectStoreSerializer, UpdateItemSerializer

def _apply(request, change):
    """Memuat keranjang, menjalankan perubahan, menyimpan, lalu mengembalikan ringkasan."""
    state = storage.load_state(request.user)
    try:
        change(state)
    except services.CartError as exc:
        return Response({"ok": False, "error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    storage.save_state(request.user, state)
    return Response({"ok": True, "cart": services.build_cart(state)})

class CartView(APIView):
    """GET: ringkasan keranjang milik user yang sedang login."""

    permission_classes = [IsAuthenticated, IsBuyer]

    def get(self, request):
        state = storage.load_state(request.user)
        return Response({"ok": True, "cart": services.build_cart(state)})

class CartItemListView(APIView):
    """POST: menambahkan produk dari catalog ke keranjang."""

    permission_classes = [IsAuthenticated, IsBuyer]

    def post(self, request):
        serializer = AddItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        return _apply(
            request,
            lambda state: services.add_item(state, data["product_id"], data["days"]),
        )

class CartItemDetailView(APIView):
    """PATCH: mengubah durasi dan/atau pilihan produk.
    DELETE: menghapus produk dari keranjang."""

    permission_classes = [IsAuthenticated, IsBuyer]

    def patch(self, request, product_id):
        serializer = UpdateItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        def change(state):
            if "days" in data:
                services.set_days(state, product_id, data["days"])
            if "selected" in data:
                services.set_selected(state, product_id, "true" if data["selected"] else "false")

        return _apply(request, change)

    def delete(self, request, product_id):
        return _apply(request, lambda state: services.remove_item(state, product_id))

class CartSelectStoreView(APIView):
    """POST: memilih atau membatalkan seluruh produk dari satu toko."""

    permission_classes = [IsAuthenticated, IsBuyer]

    def post(self, request):
        serializer = SelectStoreSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        return _apply(
            request,
            lambda state: services.set_store_selected(
                state, data["store"], "true" if data["selected"] else "false"
            ),
        )
