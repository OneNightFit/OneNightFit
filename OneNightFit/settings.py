"""
URL configuration for OneNightFit project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
"""
from django.contrib import admin
from django.urls import path, include, re_path
from django.views.static import serve
from OneNightFit.views import landing_page
from django.conf import settings

urlpatterns = [
    re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT}),

    path('admin/', admin.site.urls),
    path('', landing_page, name='landing_page'),
    path('inspo/', include('inspo.urls')),
    path('api/v1/inspo/', include('inspo.api_urls')),
    path('catalog/', include('catalog.urls')),
    path('', include('cart.urls')),
    path('', include('authentication.urls')),
    path('api/v1/catalog/', include('catalog.api_urls')),
    path('api/v1/auth/', include('authentication.api_urls')),
    path('api-auth/', include('rest_framework.urls')),
    path('api/v1/cart/', include('cart.api_urls')),
]