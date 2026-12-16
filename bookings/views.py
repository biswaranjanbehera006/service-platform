import razorpay
from decimal import Decimal, ROUND_HALF_UP
from django.shortcuts import render, redirect, get_object_or_404
from django.http import Http404
from django.views.decorators.http import require_POST
from html import escape
from django.contrib.auth.decorators import login_required
from django.contrib import messages

from django.conf import settings
import requests
import json
from .forms import BookingForm
from .models import Booking
from providers.models import Provider

from django.db import transaction
import logging

logger = logging.getLogger(__name__)


# =====================================================
# 🔥 RAZORPAY CLIENT
# =====================================================

client = razorpay.Client(auth=(

    settings.RAZORPAY_KEY_ID,

    settings.RAZORPAY_KEY_SECRET
))


# =====================================================
# 📧 SEND EMAIL USING BREVO API
# =====================================================

def send_booking_email(subject, message, recipient):

    try:

        url = "https://api.brevo.com/v3/smtp/email"

        payload = json.dumps({

            "sender": {

                "name": "ServiceHub",

                "email": settings.DEFAULT_FROM_EMAIL
            },

            "to": [

                {
                    "email": recipient
                }
            ],

            "subject": subject,

            "htmlContent": f"""

                <div style="font-family: Arial;">

                    <h2>{escape(subject)}</h2>

                    <p>{escape(message)}</p>

                </div>

            """
        })

        headers = {

            'accept': 'application/json',

            'api-key': settings.BREVO_API_KEY,

            'content-type': 'application/json'
        }

        response = requests.post(

            url,

            headers=headers,

            data=payload,
            timeout=30
        )

        response.raise_for_status()

    except Exception:

        logger.warning("Booking email delivery failed")



# =====================================================
# 💳 PAYMENT PAGE
# =====================================================

@login_required
def payment_page(request, booking_id):
    if not settings.RAZORPAY_KEY_ID.startswith("rzp_test_"):
        messages.error(request, "Only Razorpay Test Mode is supported.")
        return redirect("user_dashboard")


    try:
        with transaction.atomic():

            booking = get_object_or_404(
                Booking.objects.select_for_update(),
                id=booking_id,
                user=request.user
            )

            # ALREADY PAID
            if booking.is_paid:
                messages.info(
                    request,
                    "Booking already paid."
                )
                return redirect('user_dashboard')

            # VALIDATE BOOKING STATUS
            if booking.status != 'pending':
                messages.error(
                    request,
                    "This booking cannot be paid."
                )
                return redirect('user_dashboard')

            # CALCULATE PAYMENT AMOUNT
            amount = int(booking.amount * 100)

            if amount <= 0:
                messages.error(
                    request,
                    "Invalid payment amount."
                )
                return redirect('user_dashboard')

            # CHECK EXISTING ORDER
            order_id = booking.razorpay_order_id

            if not order_id and (
                booking.payment_id or ''
            ).startswith('order_'):
                order_id = booking.payment_id

            # REUSE EXISTING ORDER
            if order_id:
                payment = client.order.fetch(order_id)

            # CREATE NEW ORDER
            else:
                payment = client.order.create({
                    "amount": amount,
                    "currency": "INR",
                    "receipt": f"booking_{booking.id}"
                })

            # VALIDATE ORDER
            if (
                payment['amount'] != amount
                or payment['currency'] != 'INR'
                or payment['status'] == 'paid'
            ):
                messages.error(
                    request,
                    "Order requires payment review."
                )
                return redirect('user_dashboard')

            # SAVE RAZORPAY ORDER ID
            booking.razorpay_order_id = payment['id']

            # TEMPORARY COMPATIBILITY
            booking.payment_id = payment['id']

            booking.save(update_fields=[
                'razorpay_order_id',
                'payment_id'
            ])

    except Http404:
        raise

    except Exception:
        logger.exception("Razorpay order error")

        messages.error(
            request,
            "Unable to process payment order."
        )

        return redirect('user_dashboard')

    # PAYMENT CONTEXT
    context = {
        'booking': booking,
        'payment': payment,
        'razorpay_key': settings.RAZORPAY_KEY_ID,
        'amount': booking.amount
    }

    return render(
        request,
        'bookings/payment.html',
        context
    )


# =====================================================
# 📦 CREATE BOOKING
# =====================================================

@login_required
def create_booking(request):

    if request.user.role != 'customer':

        messages.error(

            request,

            "Only customers can book services."
        )

        return redirect('home')

    service_id = request.GET.get('service')

    if request.method == 'POST':

        form = BookingForm(request.POST)

        if form.is_valid():

            booking = form.save(commit=False)

            booking.user = request.user

            booking.amount = Decimal(
                str(booking.service.price)
            ).quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP
            )

            booking.payment_status = 'pending'

            service = booking.service

            if not booking.service.is_active or booking.amount <= 0:
                messages.error(request, "Service is unavailable.")
                return redirect('home')
            if not Provider.objects.filter(services=service, is_available=True, user__is_active=True).exists():
                messages.error(request, "No provider available right now.")
                return redirect('home')
            booking.provider = None
            booking.status = 'pending'
            booking.save()

            messages.success(

                request,

                "Booking created successfully!"
            )

            # =========================================
            # IMPORTANT FIX
            # =========================================

            return redirect(

                'payment_page',

                booking_id=booking.id
            )

        else:

            messages.error(

                request,

                "Please correct the errors."
            )

    else:

        form = BookingForm()

        if service_id:

            form.fields['service'].initial = service_id

    return render(

        request,

        'bookings/booking_form.html',

        {
            'form': form
        }
    )


# =====================================================
# ✅ PAYMENT SUCCESS
# =====================================================

def reserve_provider(booking, exclude_id=None):
    candidates = Provider.objects.filter(
        services=booking.service, is_available=True, user__is_active=True,
        user__provider_application__status='approved',
    ).exclude(pk=exclude_id).order_by('-rating', '-experience', 'pk')
    for pk in list(candidates.values_list('pk', flat=True)):
        provider = Provider.objects.select_for_update().filter(pk=pk, is_available=True, user__is_active=True).first()
        if provider and not Booking.objects.filter(provider=provider, status__in=['pending', 'accepted']).exists():
            provider.is_available = False
            provider.save(update_fields=['is_available'])
            booking.provider = provider
            return True
    return False


def finalize_captured_payment(booking, payment, signature=''):
    # Caller holds the booking row lock inside an atomic transaction.
    if (payment.get('order_id') != booking.razorpay_order_id
            or payment.get('amount') != int(booking.amount * 100)
            or payment.get('currency') != 'INR'
            or payment.get('status') != 'captured'
            or payment.get('captured') is not True
            or payment.get('amount_refunded') != 0
            or not payment.get('id')):
        raise ValueError('Payment does not match booking.')
    if Booking.objects.filter(razorpay_payment_id=payment['id']).exclude(pk=booking.pk).exists():
        raise ValueError('Payment already belongs to another booking.')
    if not booking.provider_id:
        reserve_provider(booking)
    booking.is_paid = True
    booking.payment_status = 'success'
    booking.payment_id = payment['id']
    booking.razorpay_payment_id = payment['id']
    booking.razorpay_signature = signature
    booking.save(update_fields=[
        'provider', 'is_paid', 'payment_status', 'payment_id',
        'razorpay_payment_id', 'razorpay_signature', 'updated_at'
    ])

    # Send notifications only after the database commit.
    def notify():
        if booking.provider_id:
            send_booking_email(
                "Test booking assigned",
                f"Customer: {booking.user.username} | Service: {booking.service.name} | "
                f"Phone: {booking.phone} | Address: {booking.address} | "
                f"Date: {booking.date} | Time: {booking.time}. Demo only; do not dispatch.",
                booking.provider.user.email
            )
        send_booking_email(
            "Test payment successful",
            f"Hi {booking.user.username}, your simulated payment for "
            f"{booking.service.name} was confirmed. No real payment was collected.",
            booking.user.email
        )

    transaction.on_commit(notify, robust=True)



@login_required(login_url='/users/login/', redirect_field_name=None)
@require_POST
def verify_payment(request, booking_id):
    if not settings.RAZORPAY_KEY_ID.startswith('rzp_test_'):
        messages.error(request, 'Only Razorpay Test Mode is supported.')
        return redirect('user_dashboard')
    try:
        with transaction.atomic():
            booking = get_object_or_404(Booking.objects.select_for_update(), pk=booking_id, user=request.user)
            if booking.is_paid:
                messages.info(request, 'Payment already confirmed.')
                return redirect('user_dashboard')
            if booking.status != 'pending' or not booking.razorpay_order_id:
                messages.warning(request, 'Booking requires payment review.')
                return redirect('user_dashboard')
            order = client.order.fetch(booking.razorpay_order_id)
            amount = int(booking.amount * 100)
            if (amount <= 0 or order.get('id') != booking.razorpay_order_id
                    or order.get('amount') != amount or order.get('currency') != 'INR'):
                raise ValueError('Order mismatch.')
            if order.get('status') != 'paid' or order.get('amount_paid') != amount or order.get('amount_due') != 0:
                messages.info(request, 'No completed payment found yet.')
                return redirect('user_dashboard')
            payments = client.order.payments(booking.razorpay_order_id).get('items', [])
            captured = [p for p in payments if p.get('status') == 'captured']
            if len(captured) != 1:
                raise ValueError('Captured payment requires review.')
            payment = client.payment.fetch(captured[0]['id'])
            finalize_captured_payment(booking, payment)
    except Http404:
        raise
    except Exception:
        logger.exception('Payment recovery failed')
        messages.error(request, 'Payment could not be verified. Please contact support; do not pay again.')
        return redirect('user_dashboard')
    if booking.provider_id:
        messages.success(request, 'Test payment recovered. Provider assigned (demo only).')
    else:
        messages.warning(request, 'Test payment recovered. Awaiting provider assignment by support.')
    return redirect('user_dashboard')


@login_required(redirect_field_name=None)
@require_POST
def payment_success(request):
    if not settings.RAZORPAY_KEY_ID.startswith("rzp_test_"):
        messages.error(request, "Only Razorpay Test Mode is supported.")
        return redirect("user_dashboard")

    data = {
        key: request.POST.get(key, '')
        for key in ('razorpay_order_id', 'razorpay_payment_id', 'razorpay_signature')
    }
    if not all(data.values()):
        messages.error(request, "Payment verification failed. Access denied.")
        return redirect('user_dashboard')

    try:
        with transaction.atomic():
            booking = Booking.objects.select_for_update().filter(
                razorpay_order_id=data['razorpay_order_id'],
                user=request.user
            ).first()
            if not booking:
                messages.error(request, "Access denied.")
                return redirect('user_dashboard')

            # Verify against the order stored on the server.
            data['razorpay_order_id'] = booking.razorpay_order_id
            client.utility.verify_payment_signature(data)

            if booking.is_paid:
                if booking.razorpay_payment_id == data['razorpay_payment_id']:
                    messages.info(request, "Payment already confirmed.")
                else:
                    messages.error(request, "Payment requires review.")
                return redirect('user_dashboard')

            if booking.status != 'pending':
                messages.error(request, "Booking requires payment review.")
                return redirect('user_dashboard')

            payment = client.payment.fetch(data['razorpay_payment_id'])
            if (
                payment.get('id') != data['razorpay_payment_id']
                or payment.get('order_id') != booking.razorpay_order_id
                or payment.get('amount') != int(booking.amount * 100)
                or payment.get('currency') != 'INR'
                or payment.get('status') != 'captured'
            ):
                messages.error(request, "Payment verification failed. Access denied.")
                return redirect('user_dashboard')

            finalize_captured_payment(booking, payment, data['razorpay_signature'])

    except razorpay.errors.SignatureVerificationError:
        messages.error(request, "Payment verification failed. Access denied.")
        return redirect('user_dashboard')
    except Exception:
        logger.exception("Payment confirmation error")
        messages.error(request, "Payment could not be confirmed. Please contact support.")
        return redirect('user_dashboard')

    if booking.provider_id:
        messages.success(request, "Test payment successful! Provider assigned (demo only).")
    else:
        messages.warning(request, "Test payment confirmed. No provider available; awaiting manual assignment by support.")
    return redirect('user_dashboard')


# =====================================================
# ❌ PAYMENT FAILED
# =====================================================

@login_required
def payment_failed(request):

    messages.error(

        request,

        "Payment Failed!"
    )

    return redirect('home')


# =====================================================
# 🔥 ASSIGN NEXT PROVIDER
# =====================================================

def assign_next_provider(booking):
    old_id = booking.provider_id
    if reserve_provider(booking, exclude_id=old_id):
        booking.status = 'pending'
        booking.save(update_fields=['provider', 'status', 'updated_at'])
        transaction.on_commit(lambda: send_booking_email(
            'Test booking reassigned', 'Demo only; do not dispatch.', booking.provider.user.email
        ), robust=True)
        return True
    return False


# =====================================================
# 🔄 UPDATE STATUS
# =====================================================

@login_required
@require_POST
@transaction.atomic
def update_booking_status(request, booking_id, status):

    booking = get_object_or_404(

        Booking.objects.select_for_update(),

        id=booking_id
    )

    # SECURITY
    if not booking.is_paid or booking.payment_status != 'success' or not booking.provider_id or booking.provider.user != request.user:

        messages.error(

            request,

            "Unauthorized"
        )

        return redirect('home')

    if (status not in ('accepted', 'rejected', 'completed') or
        (status in ('accepted', 'rejected') and booking.status != 'pending') or
        (status == 'completed' and booking.status != 'accepted')):
        messages.error(request, "Invalid booking status transition.")
        return redirect('provider_dashboard')

    # ACCEPT
    if status == 'accepted':

        booking.status = 'accepted'

        booking.save()

        send_booking_email(

            "✅ Booking Accepted",

            f"""
Hi {booking.user.username},

Your booking has been accepted.

Provider:
{booking.provider.user.username}
            """,

            booking.user.email
        )

    # REJECT
    elif status == 'rejected':

        booking.provider.is_available = True

        booking.provider.save()

        reassigned = assign_next_provider(
            booking
        )

        if not reassigned:

            booking.status = 'rejected'

            booking.save()

            send_booking_email(

                "❌ Booking Rejected",

                """
No provider available right now.
                """,

                booking.user.email
            )

    # COMPLETE
    elif status == 'completed':

        booking.status = 'completed'

        booking.save()

        booking.provider.is_available = True

        booking.provider.save()

        send_booking_email(

            "🎉 Service Completed",

            f"""
Hi {booking.user.username},

Your service has been completed successfully.

Please give your rating & review.
            """,

            booking.user.email
        )

    messages.success(

        request,

        f"Booking {status}"
    )

    return redirect(
        'provider_dashboard'
    )


# =====================================================
# ⭐ RATE BOOKING
# =====================================================

@login_required
def rate_booking(request, id):

    booking = get_object_or_404(

        Booking,

        id=id,

        user=request.user
    )

    if booking.status != 'completed':

        messages.error(

            request,

            "Only completed bookings can be rated."
        )

        return redirect(
            'user_dashboard'
        )

    if request.method == 'POST':

        try:
            rating = int(request.POST.get('rating', ''))
        except (ValueError, TypeError):
            rating = 0
        if not 1 <= rating <= 5:
            messages.error(request, 'Rating must be between 1 and 5.')
            return redirect('rate_booking', id=booking.id)
        booking.rating = rating

        booking.review = request.POST.get(
            'review'
        )

        booking.save()

        provider = booking.provider
        if provider is None:
            messages.success(request, 'Review added successfully!')
            return redirect('user_dashboard')

        all_ratings = Booking.objects.filter(

            provider=provider,

            rating__isnull=False
        )

        avg = sum(

            b.rating for b in all_ratings

        ) / all_ratings.count()

        provider.rating = round(avg, 1)

        provider.save()

        messages.success(

            request,

            "Review added successfully!"
        )

        return redirect(
            'user_dashboard'
        )

    return render(

        request,

        'bookings/rate.html',

        {
            'booking': booking
        }
    )
