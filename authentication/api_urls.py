from django.urls import path
from rest_framework.authtoken import views as authtoken_views
from . import api_views

app_name = "authentication_api"

urlpatterns = [
    path("token/", authtoken_views.obtain_auth_token, name="api_token_auth"),
    path("signup/", api_views.api_signup, name="api_signup"),
    path("login/", api_views.api_login, name="api_login"),
    path("logout/", api_views.api_logout, name="api_logout"),
    path("profile/", api_views.api_profile, name="api_profile"),
    path("profile/password/", api_views.api_change_password, name="api_change_password"),
    path("profile/rentals/", api_views.api_rentals, name="api_rentals"),
    path("profile/shop-report/", api_views.api_shop_report, name="api_shop_report"),
]