from rest_framework import serializers
from .models import Profile


class ProfileSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    first_name = serializers.CharField(source="user.first_name", required=False, allow_blank=True)
    last_name = serializers.CharField(source="user.last_name", required=False, allow_blank=True)

    # Read-only properties dari model Profile
    display_name = serializers.CharField(read_only=True)
    initials = serializers.CharField(read_only=True)
    masked_phone = serializers.CharField(read_only=True)
    favorite_style_labels = serializers.ListField(read_only=True)

    class Meta:
        model = Profile
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "display_name",
            "initials",
            "role",
            "shop_name",
            "shop_description",
            "phone_number",
            "masked_phone",
            "city",
            "clothing_size",
            "height_cm",
            "chest_cm",
            "waist_cm",
            "favorite_styles",
            "favorite_style_labels",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "role", "created_at", "updated_at"]

    def update(self, instance, validated_data):
        # Update field bawaan User (first_name, last_name) jika dikirim
        user_data = validated_data.pop("user", {})
        user = instance.user
        if "first_name" in user_data:
            user.first_name = user_data["first_name"]
        if "last_name" in user_data:
            user.last_name = user_data["last_name"]
        user.save()

        # Update field Profile (clothing_size, height_cm, dll.)
        return super().update(instance, validated_data)