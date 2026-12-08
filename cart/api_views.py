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
