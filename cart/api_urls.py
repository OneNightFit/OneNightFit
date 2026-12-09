from django.urls import path

from . import api_views

app_name = "cart_api"

urlpatterns = [
    path("", api_views.CartView.as_view(), name="cart"),
    path("items/", api_views.CartItemListView.as_view(), name="items"),
    path("items/<uuid:product_id>/", api_views.CartItemDetailView.as_view(), name="item_detail"),
    path("select-store/", api_views.CartSelectStoreView.as_view(), name="select_store"),
    path("checkout/", api_views.CartCheckoutView.as_view(), name="checkout"),
    path("rentals/", api_views.RentalListView.as_view(), name="rental_list"),
    path("rentals/report/", api_views.SellerReportView.as_view(), name="rental_report"),
    path("rentals/<int:rental_id>/approve/", api_views.RentalApproveView.as_view(), name="rental_approve"),
    path("rentals/<int:rental_id>/return/", api_views.RentalReturnView.as_view(), name="rental_return"),
]
