"""
URL configuration for service_platform project.
"""

from django.contrib import admin
from django.urls import path, include
from django.http import HttpResponse

from django.conf import settings
from django.conf.urls.static import static


def health_check(request):
    return HttpResponse("OK", content_type="text/plain")


urlpatterns = [
    path("healthz/", health_check, name="health_check"),


    # =========================================
    # 🔐 DJANGO ADMIN
    # =========================================
    path(
        'admin/',
        admin.site.urls
    ),

    # =========================================
    # 🏠 MAIN SERVICES APP
    # =========================================
    path(
        '',
        include('services.urls')
    ),

    # =========================================
    # 📦 BOOKINGS + PAYMENT
    # =========================================
    path(
        'booking/',
        include('bookings.urls')
    ),

    # =========================================
    # 👤 USERS
    # =========================================
    path(
        'users/',
        include('users.urls')
    ),

    # =========================================
    # 👨‍🔧 PROVIDERS
    # =========================================
    path(
        'provider/',
        include('providers.urls')
    ),

    # =========================================
    # 🛠 ADMIN PANEL
    # =========================================
    path(
        'admin-panel/',
        include('admin_panel.urls')
    ),

    # =========================================
    # 📩 CONTACT
    # =========================================
    path(
        'contact/',
        include('contact.urls')
    ),
]


# =========================================
# 📂 MEDIA FILES
# =========================================
if settings.DEBUG:

    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT
    )


# =========================================
# 📂 STATIC FILES
# =========================================
if settings.DEBUG:

    urlpatterns += static(
        settings.STATIC_URL,
        document_root=settings.STATIC_ROOT
    )