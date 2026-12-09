from rest_framework import serializers

from . import services

class AddItemSerializer(serializers.Serializer):
    product_id = serializers.UUIDField()
    size = serializers.ChoiceField(choices=("S", "M", "L", "XL"), required=False)
    days = serializers.IntegerField(
        min_value=services.MIN_DAYS,
        max_value=services.MAX_DAYS,
        default=services.MIN_DAYS,
    )

class UpdateItemSerializer(serializers.Serializer):
    days = serializers.IntegerField(
        min_value=services.MIN_DAYS,
        max_value=services.MAX_DAYS,
        required=False,
    )
    selected = serializers.BooleanField(required=False)

    def validate(self, data):
        if "days" not in data and "selected" not in data:
            raise serializers.ValidationError("Kirim minimal satu field: days atau selected.")
        return data

class SelectStoreSerializer(serializers.Serializer):
    store = serializers.CharField(max_length=100)
    selected = serializers.BooleanField()

class CheckoutSerializer(serializers.Serializer):
    shipping = serializers.DictField(child=serializers.CharField(max_length=20))
    payment = serializers.CharField(max_length=20)
