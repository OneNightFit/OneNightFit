from django.db.models import Avg, Count, Exists, OuterRef, Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    parser_classes,
    permission_classes,
)
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from cart.catalog import unavailable_product_ids
from cart.models import CartItem
from catalog.models import Product
from catalog.permissions import IsProductSellerOrReadOnly
from catalog.serializers import ProductSerializer


def product_queryset(user=None):
    products = Product.objects.select_related("seller", "seller__profile").annotate(
        avg_score=Avg("ratings__score"),
        ratings_cnt=Count("ratings", distinct=True),
    )
    if user and user.is_authenticated:
        products = products.annotate(
            in_cart_for_user=Exists(
                CartItem.objects.filter(cart__user=user, product_id=OuterRef("pk"))
            )
        )
    return products


@api_view(["GET", "HEAD", "POST"])
@parser_classes([JSONParser, FormParser, MultiPartParser])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([IsProductSellerOrReadOnly])
def product_list(request):
    if request.method in ("GET", "HEAD"):
        unavailable_ids = unavailable_product_ids()
        products = product_queryset(request.user).exclude(pk__in=unavailable_ids)
        if IsProductSellerOrReadOnly.is_seller(request.user):
            products = products.filter(seller=request.user)

        products = products.order_by("name", "id")
        categories = [
            value.strip()
            for value in request.query_params.getlist("category")
            if value.strip()
        ]
        name = request.query_params.get("name", "").strip()
        query = request.query_params.get("q", "").strip()
        if categories:
            products = products.filter(category__in=categories)
        if name:
            products = products.filter(name__icontains=name)
        elif query:
            products = products.filter(Q(name__icontains=query) | Q(description__icontains=query))
        serializer = ProductSerializer(products, many=True, context={"request": request})
        return Response(serializer.data)

    serializer = ProductSerializer(data=request.data, context={"request": request})
    serializer.is_valid(raise_exception=True)
    serializer.save(seller=request.user)
    return Response(serializer.data, status=status.HTTP_201_CREATED)


@api_view(["GET", "HEAD", "PUT", "PATCH", "DELETE"])
@parser_classes([JSONParser, FormParser, MultiPartParser])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([IsProductSellerOrReadOnly])
def product_detail(request, product_id):
    product = get_object_or_404(product_queryset(request.user), pk=product_id)
    # DRF's function-view permission decorator checks view-level permissions;
    # explicitly enforce the owner check for unsafe detail requests.
    permission = IsProductSellerOrReadOnly()
    if not permission.has_object_permission(request, None, product):
        return Response({"detail": permission.message}, status=status.HTTP_403_FORBIDDEN)

    if request.method in ("GET", "HEAD"):
        serializer = ProductSerializer(product, context={"request": request})
        return Response(serializer.data)
    if request.method == "DELETE":
        product.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    serializer = ProductSerializer(
        product,
        data=request.data,
        partial=request.method == "PATCH",
        context={"request": request},
    )
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return Response(serializer.data)


@api_view(["POST"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
@permission_classes([IsAuthenticated])
def product_wishlist(request, product_id):
    product = get_object_or_404(product_queryset(request.user), pk=product_id)
    if product.wishlisted_by.filter(pk=request.user.pk).exists():
        product.wishlisted_by.remove(request.user)
    else:
        product.wishlisted_by.add(request.user)
    serializer = ProductSerializer(product, context={"request": request})
    return Response(serializer.data)
