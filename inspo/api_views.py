
import uuid

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404

from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.permissions import IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.response import Response
from rest_framework.views import APIView

from catalog.models import Product
from inspo.models import Post, Tag, Bookmark, Like
from inspo.views import (
    UPLOAD_CATEGORIES,
    TAG_ALIASES,
    _clean_hashtags,
    _validate_image,
)
from inspo.serializers import PostSerializer, PostDetailSerializer


# =========================================================
# HELPER FUNCTIONS
# =========================================================

def _clean_product_ids(raw):
    """
    Mengubah string UUID yang dipisahkan koma menjadi list UUID.
    Maksimal 10 produk, tanpa duplikat, dan mengabaikan UUID invalid.
    """
    ids = []

    for token in str(raw).split(","):
        try:
            uid = uuid.UUID(token.strip())
        except (ValueError, AttributeError):
            continue

        if uid not in ids:
            ids.append(uid)

    return ids[:10]


def _product_image(product, request):
    src = product.image_src

    if src and src.startswith("/"):
        return request.build_absolute_uri(src)

    return src or ""


def _product_payload(p, request, full=False):
    data = {
        "id": str(p.pk),
        "name": p.name,
        "price": str(p.price),
        "image_url": _product_image(p, request),
    }
    if full:
        # Data lengkap untuk halaman detail produk
        data["description"] = p.description
        data["category"] = p.get_category_display()
        data["rating"] = p.average_rating
        data["review_count"] = p.rating_count
    return data


def _post_detail_data(post, request):
    """Data detail post + produk yang di-tag."""
    data = dict(PostDetailSerializer(post, context={"request": request}).data)
    data["products"] = [
        _product_payload(p, request, full=True)
        for p in post.products.all()
    ]
    return data

# =========================================================
# Post list
# =========================================================

@api_view(["GET", "POST"])
@parser_classes([JSONParser, FormParser, MultiPartParser])
@permission_classes([IsAuthenticatedOrReadOnly])
def post_list(request):

    if request.method == "GET":
        posts = Post.objects.select_related(
            "author",
            "tag",
        )

        category = request.query_params.get("kategori", "Terbaru")
        aliases = TAG_ALIASES.get(category)

        if aliases:
            condition = Q()

            for name in aliases:
                condition |= (
                    Q(tag__name__iexact=name)
                    | Q(categories__name__iexact=name)
                )

            posts = posts.filter(condition).distinct()

        if category == "Terpopuler":
            posts = posts.annotate(
                n=Count("likes")
            ).order_by("-n", "-created_at")

        query = request.query_params.get("q", "").strip()

        if query:
            posts = posts.filter(
                Q(title__icontains=query)
                | Q(caption__icontains=query)
            )

        serializer = PostSerializer(
            posts,
            many=True,
            context={"request": request},
        )

        return Response(serializer.data)

    serializer = PostSerializer(
        data=request.data,
        context={"request": request},
    )

    serializer.is_valid(raise_exception=True)
    serializer.save(author=request.user)

    return Response(
        serializer.data,
        status=status.HTTP_201_CREATED,
    )


# =========================================================
# POST DETAIL
# =========================================================

@api_view(["GET", "PUT", "PATCH", "DELETE"])
@parser_classes([JSONParser, FormParser, MultiPartParser])
@permission_classes([IsAuthenticatedOrReadOnly])
def post_detail(request, pk):

    if request.method == "GET":
        post = get_object_or_404(
            Post.objects.select_related(
                "author",
                "tag",
            ).prefetch_related(
                "hashtags",
                "categories",
                "products",
            ),
            pk=pk,
        )

        return Response(_post_detail_data(post, request))

    post = get_object_or_404(
        Post,
        pk=pk,
        author=request.user,
    )

    if request.method == "DELETE":
        post.delete()

        return Response(
            status=status.HTTP_204_NO_CONTENT,
        )

    image = request.FILES.get("image")

    if image:
        error = _validate_image(image)

        if error:
            return Response(
                {"errors": [error]},
                status=status.HTTP_400_BAD_REQUEST,
            )

    serializer = PostSerializer(
        post,
        data=request.data,
        partial=request.method == "PATCH",
        context={"request": request},
    )

    serializer.is_valid(raise_exception=True)
    post = serializer.save()

    # Update kategori hanya jika field dikirim.
    if "kategori" in request.data:
        selected = [
            category.strip()
            for category in str(
                request.data.get("kategori", "")
            ).split(",")
            if category.strip() in UPLOAD_CATEGORIES
        ]

        category_tags = [
            Tag.objects.get_or_create(name=category)[0]
            for category in selected
        ]

        post.categories.set(category_tags)
        post.tag = category_tags[0] if category_tags else None

        post.save(update_fields=["tag", "updated_at"])

    # Update hashtag hanya jika field dikirim.
    if "hashtags" in request.data:
        post.hashtags.set(
            [
                Tag.objects.get_or_create(name=name)[0]
                for name in _clean_hashtags(
                    str(request.data.get("hashtags", ""))
                )
            ]
        )

    # Update produk hanya jika field dikirim.
    if "product_ids" in request.data:
        product_ids = _clean_product_ids(
            request.data.get("product_ids", "")
        )

        post.products.set(
            Product.objects.filter(pk__in=product_ids)
        )

    return Response(_post_detail_data(post, request))


# =========================================================
# CREATE POST
# =========================================================

class PostCreateView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):

        image = request.FILES.get("image")

        title = request.data.get("title", "").strip()[:100]
        caption = request.data.get("caption", "").strip()[:300]

        hashtags_raw = request.data.get("hashtags", "")

        selected = [
            category.strip()
            for category in str(
                request.data.get("kategori", "")
            ).split(",")
            if category.strip() in UPLOAD_CATEGORIES
        ]

        errors = []

        if not title:
            errors.append("Judul wajib diisi.")

        if not image:
            errors.append("Foto wajib diunggah.")
        else:
            error = _validate_image(image)

            if error:
                errors.append(error)

        if errors:
            return Response(
                {"errors": errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        category_tags = [
            Tag.objects.get_or_create(name=category)[0]
            for category in selected
        ]

        post = Post.objects.create(
            author=request.user,
            title=title,
            caption=caption,
            image=image,
            tag=category_tags[0] if category_tags else None,
        )

        post.categories.set(category_tags)

        post.hashtags.set(
            [
                Tag.objects.get_or_create(name=name)[0]
                for name in _clean_hashtags(hashtags_raw)
            ]
        )

        product_ids = _clean_product_ids(
            request.data.get("product_ids", "")
        )

        post.products.set(
            Product.objects.filter(pk__in=product_ids)
        )

        return Response(
            {"id": post.pk},
            status=status.HTTP_201_CREATED,
        )


# =========================================================
# LIKE
# =========================================================

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def like_toggle(request, pk):

    post = get_object_or_404(Post, pk=pk)

    like, created = Like.objects.get_or_create(
        user=request.user,
        post=post,
    )

    if not created:
        like.delete()

    return Response({
        "liked": created,
        "count": post.likes.count(),
    })


# =========================================================
# BOOKMARK
# =========================================================

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def bookmark_toggle(request, pk):

    post = get_object_or_404(Post, pk=pk)

    bookmarks = Bookmark.objects.filter(
        user=request.user,
        post=post,
    )

    if bookmarks.exists():
        bookmarks.delete()

        return Response({
            "saved": False,
        })

    Bookmark.objects.create(
        user=request.user,
        post=post,
    )

    return Response({
        "saved": True,
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def bookmark_list(request):

    bookmarks = (
        Bookmark.objects.filter(user=request.user)
        .select_related(
            "post",
            "post__author",
            "post__tag",
        )
        .prefetch_related(
            "post__categories",
            "post__hashtags",
        )
        .order_by("-created_at")
    )

    posts = [bookmark.post for bookmark in bookmarks]

    serializer = PostSerializer(
        posts,
        many=True,
        context={"request": request},
    )

    return Response(serializer.data)


# =========================================================
# PRODUCT LIST
# =========================================================

@api_view(["GET"])
@permission_classes([IsAuthenticatedOrReadOnly])
def product_list(request):
    """Mengambil daftar produk katalog ONF untuk form upload."""

    products = Product.objects.all().order_by("name")

    data = [
        _product_payload(product, request)
        for product in products
    ]

    return Response(data)
