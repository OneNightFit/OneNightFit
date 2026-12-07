from django.urls import path
from . import api_views

app_name = "authentication_api"

urlpatterns = [
    path("signup/", api_views.api_signup, name="api_signup"),
    path("login/", api_views.api_login, name="api_login"),
    path("logout/", api_views.api_logout, name="api_logout"),
    path("profile/", api_views.api_profile, name="api_profile"),
    path("profile/password/", api_views.api_change_password, name="api_change_password"),
]