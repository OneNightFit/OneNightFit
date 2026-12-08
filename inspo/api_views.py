from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.response import Response
from rest_framework.views import APIView


from inspo.models import Post, Tag, Bookmark, Like
from inspo.views import UPLOAD_CATEGORIES, _clean_hashtags, _validate_image
from inspo.serializers import PostSerializer, PostDetailSerializer
from inspo.views import TAG_ALIASES


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticatedOrReadOnly])
def post_list(request):
    if request.method == "GET":
        posts = Post.objects.select_related("author", "tag")

        category = request.query_params.get("kategori", "Terbaru")
        aliases = TAG_ALIASES.get(category)
        if aliases:
            cond = Q()
            for name in aliases:
                cond |= Q(tag__name__iexact=name) | Q(categories__name__iexact=name)
            posts = posts.filter(cond).distinct()
        if category == "Terpopuler":
            posts = posts.annotate(n=Count("likes")).order_by("-n", "-created_at")

        q = request.query_params.get("q", "").strip()
        if q:
            posts = posts.filter(Q(title__icontains=q) | Q(caption__icontains=q))

        return Response(PostSerializer(posts, many=True, context={"request": request}).data)

    serializer = PostSerializer(data=request.data, context={"request": request})
    serializer.is_valid(raise_exception=True)
    serializer.save(author=request.user)
    return Response(serializer.data, status=status.HTTP_201_CREATED)


@api_view(["GET", "PUT", "PATCH", "DELETE"])
@permission_classes([IsAuthenticatedOrReadOnly])
def post_detail(request, pk):
    if request.method == "GET":
        post = get_object_or_404(
            Post.objects.select_related("author", "tag").prefetch_related("hashtags", "categories"),
            pk=pk
        )
        return Response(PostDetailSerializer(post, context={"request": request}).data)

    post = get_object_or_404(Post, pk=pk, author=request.user)
    if request.method == "DELETE":
        post.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    image = request.FILES.get("image")
    if image:
        err = _validate_image(image)
        if err:
            return Response({"errors": [err]}, status=status.HTTP_400_BAD_REQUEST)

    serializer = PostSerializer(
        post, data=request.data, partial=request.method == "PATCH",
        context={"request": request},
    )
    serializer.is_valid(raise_exception=True)
    post = serializer.save()

    # Kategori & hashtag hanya diubah kalau field-nya memang dikirim,
    # supaya PATCH yang cuma ganti judul tidak menghapus keduanya.
    if "kategori" in request.data:
        selected = [
            k.strip()
            for k in str(request.data.get("kategori", "")).split(",")
            if k.strip() in UPLOAD_CATEGORIES
        ]
        cat_tags = [Tag.objects.get_or_create(name=c)[0] for c in selected]
        post.categories.set(cat_tags)
        post.tag = cat_tags[0] if cat_tags else None
        post.save(update_fields=["tag", "updated_at"])
    if "hashtags" in request.data:
        post.hashtags.set(
            [Tag.objects.get_or_create(name=n)[0]
             for n in _clean_hashtags(str(request.data.get("hashtags", "")))]
        )

    return Response(PostDetailSerializer(post, context={"request": request}).data)


class PostCreateView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        image = request.FILES.get("image")
        title = request.data.get("title", "").strip()[:100]
        caption = request.data.get("caption", "").strip()[:300]
        hashtags_raw = request.data.get("hashtags", "")
        selected = [
            k.strip()
            for k in str(request.data.get("kategori", "")).split(",")
            if k.strip() in UPLOAD_CATEGORIES
        ]

        errors = []
        if not title:
            errors.append("Judul wajib diisi.")
        if not image:
            errors.append("Foto wajib diunggah.")
        else:
            err = _validate_image(image)
            if err:
                errors.append(err)
        if errors:
            return Response({"errors": errors}, status=status.HTTP_400_BAD_REQUEST)

        cat_tags = [Tag.objects.get_or_create(name=c)[0] for c in selected]
        post = Post.objects.create(
            author=request.user,
            title=title,
            caption=caption,
            image=image,
            tag=cat_tags[0] if cat_tags else None,
        )
        post.categories.set(cat_tags)
        post.hashtags.set(
            [Tag.objects.get_or_create(name=n)[0] for n in _clean_hashtags(hashtags_raw)]
        )
        return Response({"id": post.pk}, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def like_toggle(request, pk):
    post = get_object_or_404(Post, pk=pk)
    like, created = Like.objects.get_or_create(user=request.user, post=post)
    if not created:
        like.delete()
    return Response({"liked": created, "count": post.likes.count()})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def bookmark_toggle(request, pk):
    post = get_object_or_404(Post, pk=pk)
    qs = Bookmark.objects.filter(user=request.user, post=post)
    if qs.exists():
        qs.delete()
        return Response({"saved": False})
    Bookmark.objects.create(user=request.user, post=post)
    return Response({"saved": True})

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def bookmark_list(request):
    bookmarks = (
        Bookmark.objects.filter(user=request.user)
        .select_related("post", "post__author", "post__tag")
        .prefetch_related("post__categories", "post__hashtags")
        .order_by("-id")
    )
    posts = [b.post for b in bookmarks]
    return Response(PostSerializer(posts, many=True, context={"request": request}).data)