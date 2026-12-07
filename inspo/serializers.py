from django.utils.html import strip_tags
from rest_framework import serializers

from inspo.models import Post


class PostSerializer(serializers.ModelSerializer):
    image = serializers.ImageField(write_only=True, required=False)  
    image_url = serializers.SerializerMethodField()
    category = serializers.CharField(source="tag.name", read_only=True, default="")
    author = serializers.SerializerMethodField()
    kind = serializers.SerializerMethodField()
    is_owner = serializers.SerializerMethodField()
    liked = serializers.SerializerMethodField()
    like_count = serializers.SerializerMethodField()

    class Meta:
        model = Post
        fields = [
            "id", "title", "caption", "price", "image", "image_url",
            "category", "author", "kind", "is_owner", "liked", "like_count",
        ]
        read_only_fields = ["id", "price"]

    def validate_title(self, value):
        value = strip_tags(value).strip()
        if not value:
            raise serializers.ValidationError("Title cannot be empty.")
        return value

    def validate_caption(self, value):
        value = strip_tags(value)
        if len(value) > 300:
            raise serializers.ValidationError("Caption maximum is 300 characters.")
        return value

    def validate_image(self, value):
        if value.size > 5 * 1024 * 1024:
            raise serializers.ValidationError("Image maximum is 5 MB.")
        return value

    def get_image_url(self, obj):
        src = obj.image_src
        request = self.context.get("request")
        if src.startswith("/") and request is not None:
            return request.build_absolute_uri(src)      # foto unggahan -> URL absolut
        return src

    def get_author(self, obj):
        return obj.author.get_username() if obj.author else "ONF"

    def get_kind(self, obj):
        return "user" if obj.author_id else "api"

    def get_is_owner(self, obj):
        request = self.context.get("request")
        return bool(request and request.user.is_authenticated and obj.author_id == request.user.id)

    def get_liked(self, obj):
        request = self.context.get("request")
        if request is None or not request.user.is_authenticated:
            return False
        return obj.likes.filter(user=request.user).exists()

    def get_like_count(self, obj):
        return obj.likes.count()

class PostDetailSerializer(PostSerializer):
    hashtags = serializers.SerializerMethodField()
    categories = serializers.SerializerMethodField()
    saved = serializers.SerializerMethodField()
    
    class Meta(PostSerializer.Meta):
        fields = PostSerializer.Meta.fields + ["hashtags", "categories", "created_at", "saved"]
        
    def get_hashtags(self, obj):
        return [t.name for t in obj.hashtags.all()]
    
    def get_categories(self, obj):
        return [t.name for t in obj.categories.all()]
    
    def get_saved (self, obj):
        request = self.context.get("request")
        if request is None or not request.user.is_authenticated:
            return False
        return obj.bookmarks.filter(user=request.user).exists()