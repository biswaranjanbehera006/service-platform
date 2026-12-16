from service_platform.test_helpers import SafeCase
from .models import EmailOTP
from .forms import RegisterForm
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta
from unittest.mock import patch

class UserTests(SafeCase):
    def test_otp_generation(self):
        otp = EmailOTP(user=self.user()); code = otp.generate_otp()
        self.assertRegex(code, r'^\d{6}$'); self.assertTrue(otp.is_valid())
    def test_otp_expiry(self):
        otp = EmailOTP.objects.create(user=self.user(), otp='123456')
        EmailOTP.objects.filter(pk=otp.pk).update(created_at=timezone.now()-timedelta(minutes=6))
        otp.refresh_from_db(); self.assertFalse(otp.is_valid())
    def test_otp_used(self):
        self.assertFalse(EmailOTP.objects.create(user=self.user(), otp='123456', is_used=True).is_valid())
    def test_otp_attempt_limit(self):
        self.assertFalse(EmailOTP.objects.create(user=self.user(), otp='123456', attempts=5).is_valid())
    def test_admin_not_registerable(self):
        self.assertNotIn('admin', dict(RegisterForm().fields['role'].choices))
    def test_reset_without_verification(self):
        u=self.user(); s=self.client.session; s['reset_user_id']=u.pk; s.save()
        r=self.client.post(reverse('reset_password'), {'password1':'Changed-pass-123!', 'password2':'Changed-pass-123!'})
        self.assertRedirects(r, reverse('forgot_password'), fetch_redirect_response=False)
        u.refresh_from_db(); self.assertTrue(u.check_password('Example-pass-928!'))
    def test_external_login_redirect_blocked(self):
        self.user(); r=self.client.post(reverse('login'), {'username':'customer','password':'Example-pass-928!','next':'https://example.invalid/'})
        self.assertRedirects(r, reverse('home'), fetch_redirect_response=False)
    def test_registration_email_mocked(self):
        with patch('users.views.requests.post') as send:
            r=self.client.post(reverse('register'), {'username':'newcustomer','first_name':'Test','email':'new@example.invalid','phone':'0000000000','role':'customer','password1':'Example-pass-928!','password2':'Example-pass-928!'})
        self.assertEqual(r.status_code,302); self.assertTrue(EmailOTP.objects.filter(user__username='newcustomer',purpose='verification').exists()); send.assert_called_once()
