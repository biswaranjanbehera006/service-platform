from django.contrib.auth.models import AbstractUser
from django.db import models
import secrets
from datetime import timedelta
from django.utils import timezone

# ☁️ CLOUDINARY
from cloudinary.models import CloudinaryField


# =========================================
# 👤 CUSTOM USER MODEL
# =========================================
class User(AbstractUser):

    # 🔥 ROLE CHOICES
    ROLE_CHOICES = (

        ('customer', 'Customer'),

        ('provider', 'Provider'),

        ('admin', 'Admin'),
    )

    # =========================================
    # 👨‍💼 ROLE
    # =========================================
    role = models.CharField(

        max_length=10,

        choices=ROLE_CHOICES,

        default='customer'
    )

    # =========================================
    # 📱 PHONE NUMBER
    # =========================================
    phone = models.CharField(

        max_length=15,

        blank=True,

        null=True
    )

    # =========================================
    # ☁️ PROFILE IMAGE
    # =========================================
    profile_image = CloudinaryField(

        'profile_image',

        blank=True,

        null=True
    )

    # =========================================
    # 📧 EMAIL VERIFIED
    # =========================================
    is_email_verified = models.BooleanField(

        default=False
    )

    # =========================================
    # 🔥 STRING
    # =========================================
    def __str__(self):

        return self.username



# =========================================
# 🔐 SECURE EMAIL OTP MODEL
# =========================================
class EmailOTP(models.Model):

    PURPOSE_CHOICES = (
        ('verification', 'Email Verification'),
        ('password_reset', 'Password Reset'),
    )

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE
    )

    otp = models.CharField(max_length=6)

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    purpose = models.CharField(
        max_length=20,
        choices=PURPOSE_CHOICES,
        default='verification'
    )

    is_used = models.BooleanField(default=False)

    attempts = models.PositiveIntegerField(default=0)

    def generate_otp(self):
        self.otp = str(
            100000 + secrets.randbelow(900000)
        )

        self.created_at = timezone.now()
        self.is_used = False
        self.attempts = 0
        self.save()

        return self.otp

    def is_expired(self):
        return timezone.now() >= (
            self.created_at + timedelta(minutes=5)
        )

    def is_valid(self):
        return (
            not self.is_used
            and not self.is_expired()
            and self.attempts < 5
        )

    def __str__(self):
        return f"{self.user.email} - {self.purpose}"
