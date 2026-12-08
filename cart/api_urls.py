from django.urls import path

from . import api_views

app_name = "cart_api"

urlpatterns = [
    path("items/", api_views.cart_add, name="cart-add"),
]
