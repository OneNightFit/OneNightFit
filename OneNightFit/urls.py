"""
URL configuration for OneNightFit project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include, re_path
from OneNightFit.views import landing_page
from django.conf import settings
from django.views.static import serve
from django.conf.urls.static import static
from django.views.static import serve as serve_media

urlpatterns = [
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
    # Sajikan file upload (/media/...) juga saat DEBUG=False (production/PWS)
    re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT}),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
else:
    # PWS runs the app through Gunicorn without a separate media server.
    # Serve user uploads from the configured media directory so their URLs
    # returned by the API work in the Flutter app as well as the website.
    urlpatterns += [
        re_path(
            r"^media/(?P<path>.*)$",
            serve_media,
            {"document_root": settings.MEDIA_ROOT},
        ),
    ]
