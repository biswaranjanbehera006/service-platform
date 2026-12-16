from django.shortcuts import render, redirect, get_object_or_404

from django.contrib.auth import authenticate, login, logout

from django.contrib.auth.decorators import login_required

from django.contrib import messages

from django.conf import settings




import requests
import json


import secrets
from datetime import timedelta
from django.db import transaction
from django.views.decorators.http import require_POST
from django.utils import timezone
from django.utils.html import escape
from django.utils.http import url_has_allowed_host_and_scheme
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.contrib.auth.tokens import default_token_generator


from .forms import RegisterForm

from .models import EmailOTP, User

from providers.models import ProviderApplication

from bookings.models import Booking


# =========================
# ✅ REGISTER
# =========================
def register_view(request):

    if request.method == 'POST':

        form = RegisterForm(

            request.POST,

            request.FILES
        )

        if form.is_valid():

            try:

                # =========================
                # 🔥 CREATE USER
                # =========================
                user = form.save(commit=False)

                # 🔥 SAVE NAME
                user.first_name = form.cleaned_data.get(
                    'first_name'
                )

                # 🔥 SAVE PHONE
                user.phone = form.cleaned_data.get(
                    'phone'
                )

                # 🔥 EMAIL VERIFICATION REQUIRED
                user.is_active = False

                user.is_email_verified = False

                user.save()

                # =========================
                # 🔥 PROVIDER APPLICATION
                # =========================
                if user.role == 'provider':

                    application = ProviderApplication.objects.create(

                        user=user,

                        aadhar_card=request.FILES.get(
                            'aadhar_card'
                        ),

                        passport_photo=request.FILES.get(
                            'passport_photo'
                        ),

                        cv=request.FILES.get(
                            'cv'
                        ),

                        driving_license=request.FILES.get(
                            'driving_license'
                        ),
                    )

                    services = form.cleaned_data.get(
                        'services'
                    )

                    if services:

                        application.services.set(
                            services
                        )

                # =========================
                # 🔥 CREATE OTP
                # =========================
                otp_obj = EmailOTP(user=user, purpose="verification")

                otp_obj.generate_otp()

                # =========================
                # 🔥 SEND OTP USING RESEND
                # =========================
                url = "https://api.brevo.com/v3/smtp/email"

                payload = json.dumps({
                    "sender": {
                        "name": "ServiceHub",
                        "email": settings.DEFAULT_FROM_EMAIL
                    },
                    "to": [
                        {
                            "email": user.email
                        }
                    ],
                    "subject": "Your OTP Verification Code",
                    "htmlContent": f"""
                        <h2>Email Verification</h2>
                        <p>Hello {escape(user.first_name)},</p>
                        <p>Your OTP is:</p>
                        <h1>{otp_obj.otp}</h1>
                        <p>Do not share this OTP.</p>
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

                print("BREVO STATUS:", response.status_code)
                print("BREVO RESPONSE:", response.text)

                response.raise_for_status()

                messages.success(
                    request,
                    "📧 OTP sent successfully to your email."
                )
                # =========================
                # 🔥 REDIRECT TO VERIFY PAGE
                # =========================
                return redirect(
                    'verify_email',
                    user_id=user.id
                )

            except Exception as e:

                print(
                    "REGISTER ERROR:",
                    e
                )

                messages.error(

                    request,

                    "❌ Registration failed. Please try again."
                )

                return redirect(
                    'register'
                )

        else:

            print(form.errors)

            messages.error(

                request,

                "⚠️ Please correct the errors below."
            )

    else:

        form = RegisterForm()

    return render(

        request,

        'users/register.html',

        {
            'form': form
        }
    )


# =========================
# ✅ VERIFY EMAIL
# =========================
def check_otp(otp_obj, entered):
    # Caller must hold a database row lock inside transaction.atomic().
    if not otp_obj or not otp_obj.is_valid():
        return False
    if not secrets.compare_digest(otp_obj.otp.encode(), entered.encode()):
        otp_obj.attempts += 1
        otp_obj.save(update_fields=['attempts'])
        return False
    otp_obj.is_used = True
    otp_obj.save(update_fields=['is_used'])
    return True


def verify_email(request, user_id):
    user = get_object_or_404(User, id=user_id)
    if user.is_email_verified:
        return redirect('login')
    if request.method == 'POST':
        with transaction.atomic():
            user = get_object_or_404(User.objects.select_for_update(), id=user_id)
            if user.is_email_verified:
                return redirect('login')
            otp = EmailOTP.objects.select_for_update().filter(
                user=user, purpose='verification'
            ).order_by('-created_at', '-id').first()
            if check_otp(otp, request.POST.get('otp', '').strip()):
                user.is_active = True
                user.is_email_verified = True
                user.save(update_fields=['is_active', 'is_email_verified'])
                messages.success(request, 'Email verified successfully!')
                if user.role == 'provider' and not ProviderApplication.objects.filter(
                    user=user, status='approved'
                ).exists():
                    messages.info(request, 'Your provider application requires approval.')
                    return redirect('login')
                if user.is_superuser or user.role == 'admin':
                    return redirect('login')
                login(request, user)
                return redirect('provider_dashboard' if user.role == 'provider' else 'home')
                if otp and otp.attempts >= 5:
                    messages.error(request, 'Access denied.')
            elif otp and otp.is_used:
                messages.error(request, 'OTP has already been used.')
            elif otp and otp.is_expired():
                messages.error(request, 'OTP expired.')
            elif otp:
                remaining = 5 - otp.attempts
                messages.error(
                    request,
                    f'Invalid OTP. {remaining} attempts remaining.'
                )
            else:
                messages.error(request, 'OTP not found.')
    return render(request, 'users/verify.html', {'user': user})


def login_view(request):

    next_url = request.GET.get('next') or request.POST.get('next')

    if request.method == 'POST':

        username = request.POST.get('username')

        password = request.POST.get('password')

        user = authenticate(

            request,

            username=username,

            password=password
        )

        if user:

            # =========================
            # 🚫 EMAIL VERIFICATION
            # =========================
            if not user.is_active:

                messages.warning(

                    request,

                    "📧 Please verify your email first."
                )

                return redirect(

                    'verify_email',

                    user_id=user.id
                )

            if not user.is_email_verified:

                messages.warning(

                    request,

                    "📧 Please verify your email."
                )

                return redirect(

                    'verify_email',

                    user_id=user.id
                )

            # =========================
            # 🔥 PROVIDER VALIDATION
            # =========================
            if user.role == 'provider':

                try:

                    application = ProviderApplication.objects.get(
                        user=user
                    )

                    if application.status == 'pending':

                        messages.warning(

                            request,

                            "⏳ Your provider application is under review."
                        )

                        return redirect(
                            'login'
                        )

                    elif application.status == 'rejected':

                        messages.error(

                            request,

                            "❌ Your provider application was rejected."
                        )

                        return redirect(
                            'login'
                        )

                except ProviderApplication.DoesNotExist:

                    messages.error(

                        request,

                        "⚠️ Provider application not found."
                    )

                    return redirect(
                        'register'
                    )

            # =========================
            # ✅ LOGIN USER
            # =========================
            login(
                request,
                user
            )

            messages.success(

                request,

                f"Welcome back, {user.first_name} 👋"
            )

            # =========================
            # 🔥 REDIRECT LOGIC
            # =========================
            if next_url and next_url not in ['/', 'None', '/booking/payment-success/'] and url_has_allowed_host_and_scheme(
                next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
            ):

                return redirect(next_url)

            if user.is_superuser or user.role == 'admin':

                return redirect(
                    'admin_dashboard'
                )

            elif user.role == 'provider':

                return redirect(
                    'provider_dashboard'
                )

            else:

                return redirect(
                    'home'
                )

        else:

            messages.error(

                request,

                "❌ Invalid username or password."
            )

    return render(

        request,

        'users/login.html',

        {
            'next': next_url
        }
    )


# =========================
# ✅ USER DASHBOARD
# =========================
@login_required
def user_dashboard(request):

    if request.user.role != 'customer':

        return redirect(
            'home'
        )

    bookings = Booking.objects.filter(

        user=request.user

    ).order_by('-created_at')

    return render(

        request,

        'users/dashboard.html',

        {
            'bookings': bookings
        }
    )


# =========================
# ❌ CANCEL BOOKING
# =========================
@login_required
@require_POST
def cancel_booking(request, id):

    booking = get_object_or_404(

        Booking,

        id=id,

        user=request.user
    )

    if booking.status in ['completed', 'cancelled']:

        messages.warning(

            request,

            "⚠️ This booking cannot be cancelled."
        )

        return redirect(
            'user_dashboard'
        )

    booking.status = 'cancelled'

    booking.save()

    # 🔥 MAKE PROVIDER AVAILABLE AGAIN
    if booking.provider:

        booking.provider.is_available = True

        booking.provider.save()

    messages.success(

        request,

        "❌ Booking cancelled successfully!"
    )

    return redirect(
        'user_dashboard'
    )


# =========================
# ✅ LOGOUT
# =========================
def logout_view(request):

    logout(request)

    messages.info(

        request,

        "👋 Logged out successfully."
    )

    return redirect(
        'home'
    )


# =========================
# ✅ USER PROFILE
# =========================
@login_required
def profile_view(request):

    user = request.user

    if request.method == 'POST':

        # 🔥 UPDATE NAME
        user.first_name = request.POST.get(
            'first_name'
        )

        # 🔥 UPDATE PHONE
        user.phone = request.POST.get(
            'phone'
        )

        # 🔥 UPDATE PROFILE IMAGE
        if request.FILES.get('profile_image'):

            user.profile_image = request.FILES.get(
                'profile_image'
            )

        user.save()

        messages.success(

            request,

            "✅ Profile updated successfully!"
        )

        return redirect(
            'profile'
        )

    return render(
        request,
        'users/profile.html'
    )

# =========================
# ✅ FORGOT PASSWORD
# =========================
def clear_reset(request):
    for key in ('reset_user_id', 'reset_otp_id', 'reset_token', 'reset_verified_at'):
        request.session.pop(key, None)


def forgot_password(request):
    if request.method == 'POST':
        clear_reset(request)
        email = request.POST.get('email', '').strip()
        candidates = list(User.objects.filter(email__iexact=email, is_active=True,
                                             is_email_verified=True)[:2])
        if len(candidates) == 1:
            with transaction.atomic():
                user = User.objects.select_for_update().get(pk=candidates[0].pk)
                recent = EmailOTP.objects.filter(user=user, purpose='password_reset')
                if not recent.filter(created_at__gte=timezone.now()-timedelta(minutes=1)).exists() and recent.filter(created_at__gte=timezone.now()-timedelta(hours=1)).count() < 5:
                    recent.filter(is_used=False).update(is_used=True)
                    otp = EmailOTP(user=user, purpose='password_reset')
                    otp.generate_otp()
                else:
                    otp = None
            if otp:
                try:
                    response = requests.post(
                        'https://api.brevo.com/v3/smtp/email',
                        headers={'api-key': settings.BREVO_API_KEY, 'accept': 'application/json'},
                        json={'sender': {'name': 'ServiceHub', 'email': settings.DEFAULT_FROM_EMAIL},
                              'to': [{'email': user.email}], 'subject': 'Password Reset OTP',
                              'htmlContent': f'<h2>Password Reset OTP</h2><h1>{otp.otp}</h1><p>Expires in five minutes. Do not share.</p>'},
                        timeout=30)
                    response.raise_for_status()
                    request.session['reset_user_id'] = user.pk
                    request.session['reset_otp_id'] = otp.pk
                except requests.RequestException:
                    EmailOTP.objects.filter(pk=otp.pk).update(is_used=True)
        messages.info(request, 'If eligible, an OTP has been sent. Please check your email.')
        return redirect('verify_reset_otp')
    return render(request, 'forgot_password.html')


def verify_reset_otp(request):
    if request.method == 'POST':
        with transaction.atomic():
            user = User.objects.select_for_update().filter(
                pk=request.session.get('reset_user_id'),
                is_active=True,
                is_email_verified=True
            ).first()

            otp = EmailOTP.objects.select_for_update().filter(
                pk=request.session.get('reset_otp_id'),
                user=user,
                purpose='password_reset'
            ).first() if user else None

            if user and check_otp(
                otp, request.POST.get('otp', '').strip()
            ):
                request.session.cycle_key()
                request.session['reset_token'] = (
                    default_token_generator.make_token(user)
                )
                request.session['reset_verified_at'] = (
                    timezone.now().timestamp()
                )

                return redirect('reset_password')

            if otp and otp.attempts >= 5:
                messages.error(request, 'Access denied.')

            elif otp and otp.is_used:
                messages.error(request, 'OTP has already been used.')

            elif otp and otp.is_expired():
                messages.error(request, 'OTP expired.')

            elif otp:
                remaining = 5 - otp.attempts
                messages.error(
                    request,
                    f'Invalid OTP. {remaining} attempts remaining.'
                )

            else:
                messages.error(request, 'OTP not found.')

    return render(request, 'users/verify.html')



def reset_password(request):
    with transaction.atomic():
        user = User.objects.select_for_update().filter(
            pk=request.session.get('reset_user_id'), is_active=True,
            is_email_verified=True).first()
        token = request.session.get('reset_token', '')
        verified_at = request.session.get('reset_verified_at', 0)
        if not user or not token or not 0 <= timezone.now().timestamp()-verified_at < 300 or not default_token_generator.check_token(user, token):
            clear_reset(request)
            messages.error(request, 'Please verify your reset OTP first.')
            return redirect('forgot_password')
        if request.method == 'POST':
            password1 = request.POST.get('password1', '')
            password2 = request.POST.get('password2', '')
            if not password1 or password1 != password2:
                messages.error(request, 'Passwords must be nonempty and match.')
                return redirect('reset_password')
            try:
                validate_password(password1, user)
            except ValidationError as exc:
                for error in exc.messages:
                    messages.error(request, error)
                return redirect('reset_password')
            user.set_password(password1)
            user.save(update_fields=['password'])
            EmailOTP.objects.filter(user=user, purpose='password_reset', is_used=False).update(is_used=True)
            clear_reset(request)
            messages.success(request, 'Password reset successful.')
            return redirect('login')
    return render(request, 'reset_password.html')
