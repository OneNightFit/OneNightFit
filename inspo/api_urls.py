from django.urls import path

from inspo import api_views
from rest_framework.authtoken.views import obtain_auth_token

app_name = "inspo_api"

urlpatterns = [
    path("posts/", api_views.post_list, name="post-list"),
    path("posts/<int:pk>/", api_views.post_detail, name="post-detail"),
    path("post/create/", api_views.PostCreateView.as_view(), name="api-post-create"),
    ##coba coba aj
    path("dev-login/", obtain_auth_token, name="api-dev-login"),
    path("posts/<int:pk>/like/", api_views.like_toggle, name="like"),
    path("posts/<int:pk>/bookmark/", api_views.bookmark_toggle, name="bookmark"),
    path("bookmarks/", api_views.bookmark_list, name="bookmark-list"),
    path("products/", api_views.product_list, name="product-list"),
]