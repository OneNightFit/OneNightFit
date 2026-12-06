from rest_framework.permissions import SAFE_METHODS, BasePermission


class IsProductSellerOrReadOnly(BasePermission):
    """Allow public reads, seller creation, and owner or superuser changes."""

    message = "Only the product's seller can change it."

    @staticmethod
    def is_seller(user):
        return bool(
            user.is_authenticated
            and getattr(getattr(user, "profile", None), "is_seller", False)
        )

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        if not request.user.is_authenticated:
            return False

        # A product has no owner to check until it has been created.
        if request.method == "POST" and not getattr(view, "kwargs", {}).get("product_id"):
            return request.user.is_superuser or self.is_seller(request.user)
        return True

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        return request.user.is_authenticated and (
            request.user.is_superuser or obj.seller_id == request.user.pk
        )


# Keep the previous import available to callers while the API uses the clearer
# permission class name from the Tutorial 07 contract.
IsSellerOrProductOwnerOrReadOnly = IsProductSellerOrReadOnly
