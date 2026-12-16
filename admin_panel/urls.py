from django.urls import path
from . import views

urlpatterns = [

    # =====================================================
    # 📊 ADMIN DASHBOARD
    # =====================================================
    path(
        'dashboard/',
        views.admin_dashboard,
        name='admin_dashboard'
    ),

    # =====================================================
    # 💬 USER CONTACTS
    # =====================================================
    path(
        'contacts/',
        views.user_contacts,
        name='user_contacts'
    ),

        # =====================================================
    # 📋 PROVIDER REQUESTS
    # =====================================================
    path(
        'provider-requests/',
        views.provider_requests,
        name='provider_requests'
    ),

    # 🔐 SECURE DOCUMENT ACCESS
    path(
        'provider-requests/<int:id>/document/<str:document>/',
        views.secure_provider_document,
        name='secure_provider_document'
    ),

    path(
        'provider-requests/approve/<int:id>/',
        views.approve_provider,
        name='approve_provider'
    ),

    path(
        'provider-requests/reject/<int:id>/',
        views.reject_provider,
        name='reject_provider'
    ),

    # =====================================================
    # 👤 USER MANAGEMENT
    # =====================================================
    path(
        'users/',
        views.manage_users,
        name='manage_users'
    ),

    path(
        'users/toggle/<int:id>/',
        views.toggle_user,
        name='toggle_user'
    ),

    path(
        'users/delete/<int:id>/',
        views.delete_user,
        name='delete_user'
    ),

    # =====================================================
    # 👨‍🔧 PROVIDER MANAGEMENT
    # =====================================================
    path(
        'providers/',
        views.manage_providers,
        name='manage_providers'
    ),

    path(
        'providers/toggle/<int:id>/',
        views.toggle_provider,
        name='toggle_provider'
    ),

    path(
        'providers/delete/<int:id>/',
        views.delete_provider,
        name='delete_provider'
    ),

    path(
        'providers/reviews/<int:id>/',
        views.provider_reviews,
        name='provider_reviews'
    ),

    # =========================
    # CATEGORY MANAGEMENT
    # =========================

    path(
        'categories/',
        views.manage_categories,
        name='manage_categories'
    ),

    path(
        'categories/add/',
        views.add_category,
        name='add_category'
    ),

    path(
        'categories/edit/<int:id>/',
        views.edit_category,
        name='edit_category'
    ),

    path(
        'categories/delete/<int:id>/',
        views.delete_category,
        name='delete_category'
    ),



    # =====================================================
    # 🛠 SERVICE MANAGEMENT
    # =====================================================
    path(
        'services/',
        views.manage_services,
        name='manage_services'
    ),

    path(
        'services/add/',
        views.add_service,
        name='add_service'
    ),

    path(
    'edit-service/<int:id>/',
    views.edit_service,
    name='edit_service'
),

    path(
        'services/delete/<int:id>/',
        views.delete_service,
        name='delete_service'
    ),


    # =====================================================
# 📦 BOOKING MANAGEMENT
# =====================================================
path(
    'bookings/',
    views.manage_bookings,
    name='manage_bookings'
),

]
