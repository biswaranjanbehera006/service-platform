from service_platform.test_helpers import SafeCase
from .models import ProviderApplication
from django.urls import reverse

class ProviderTests(SafeCase):
    def test_document_storage_types(self):
        for name in ('aadhar_card','passport_photo','cv','driving_license'):
            self.assertEqual(ProviderApplication._meta.get_field(name).type,'authenticated')
    def test_customer_dashboard_denied(self):
        self.client.force_login(self.user()); self.assertRedirects(self.client.get(reverse('provider_dashboard')),reverse('home'),fetch_redirect_response=False)
    def test_customer_document_denied(self):
        self.client.force_login(self.user()); self.assertEqual(self.client.get(reverse('secure_provider_document',args=[1,'cv'])).status_code,403)
    def test_provider_document_denied(self):
        p=self.provider(self.service()); self.client.force_login(p.user); self.assertEqual(self.client.get(reverse('secure_provider_document',args=[1,'cv'])).status_code,403)
    def test_unpaid_booking_hidden(self):
        s=self.service(); p=self.provider(s); b=self.booking(self.user(),s,provider=p); self.client.force_login(p.user)
        self.assertNotIn(b,self.client.get(reverse('provider_dashboard')).context['bookings'])
