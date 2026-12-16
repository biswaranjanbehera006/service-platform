from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.views.decorators.http import require_POST
from django.db.models import Sum
from bookings.views import update_booking_status

from bookings.models import Booking
from providers.models import Provider, ProviderApplication


# =========================================
# 🔐 HELPER: GET PROVIDER
# =========================================
def get_provider(user):

    try:

        return Provider.objects.get(user=user)

    except Provider.DoesNotExist:

        return None

# =========================================
# 📊 PROVIDER DASHBOARD
# =========================================
@login_required
def provider_dashboard(request):

    # 🔒 ONLY PROVIDER
    if request.user.role != 'provider':

        messages.error(
            request,
            "Access denied."
        )

        return redirect('home')

    # 🔥 GET PROVIDER
    provider = get_provider(request.user)

    # ❌ NO PROFILE
    if not provider:

        messages.error(
            request,
            "Provider profile not found."
        )

        return redirect('home')

    # ❌ NOT APPROVED
    application = ProviderApplication.objects.filter(
        user=request.user,
        status='approved'
    ).first()

    if not application:

        return render(
            request,
            'providers/pending_approval.html'
        )

    # =========================================
    # 📦 BOOKINGS
    # =========================================
    bookings = Booking.objects.filter(
        provider=provider, is_paid=True, payment_status="success"
    ).order_by('-created_at')

    # =========================================
    # 📊 ANALYTICS
    # =========================================
    total_bookings = bookings.count()

    pending_bookings = bookings.filter(
        status='pending'
    ).count()

    accepted_bookings = bookings.filter(
        status='accepted'
    ).count()

    completed_bookings = bookings.filter(
        status='completed'
    ).count()

    rejected_bookings = bookings.filter(
        status='rejected'
    ).count()

    total_earnings = bookings.filter(
        status='completed',
        payment_status='success'
    ).aggregate(total=Sum("amount"))["total"] or 0

    recent_bookings = bookings[:5]

    # =========================================
    # 🎯 CONTEXT
    # =========================================
    context = {

        'provider': provider,

        'bookings': bookings,

        'recent_bookings': recent_bookings,

        'total_bookings': total_bookings,

        'pending_bookings': pending_bookings,

        'accepted_bookings': accepted_bookings,

        'completed_bookings': completed_bookings,

        'rejected_bookings': rejected_bookings,

        'total_earnings': total_earnings,
    }

    return render(
        request,
        'providers/dashboard.html',
        context
    )

# =========================================
# ✅ ACCEPT BOOKING
# =========================================
@login_required
@require_POST
def accept_booking(request, id):
    if request.user.role != 'provider':
        messages.error(request, "Access denied.")
        return redirect('home')
    return update_booking_status(request, id, 'accepted')


# =========================================
# ❌ REJECT BOOKING
# =========================================
@login_required
@require_POST
def reject_booking(request, id):
    if request.user.role != 'provider':
        messages.error(request, "Access denied.")
        return redirect('home')
    return update_booking_status(request, id, 'rejected')


# =========================================
# ✅ COMPLETE BOOKING
# =========================================
@login_required
@require_POST
def complete_booking(request, id):
    if request.user.role != 'provider':
        messages.error(request, "Access denied.")
        return redirect('home')
    return update_booking_status(request, id, 'completed')


# =========================================
# 🌟 BECOME PROVIDER PAGE
# =========================================
def become_provider(request):

    return render(
        request,
        'providers/become_provider.html'
    )
