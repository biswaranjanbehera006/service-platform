from service_platform.test_helpers import SafeCase
from .models import Contact
from django.urls import reverse
from unittest.mock import patch

class ContactTests(SafeCase):
    @patch('contact.views.sib_api_v3_sdk.TransactionalEmailsApi')
    def test_contact_saved(self, api):
        r=self.client.post(reverse('contact'),{'name':'Test','email':'test@example.invalid','subject':'Test subject','message':'Synthetic message'})
        self.assertEqual(r.status_code,302); self.assertEqual(Contact.objects.count(),1); api.return_value.send_transac_email.assert_called_once()
    @patch('contact.views.sib_api_v3_sdk.TransactionalEmailsApi')
    def test_invalid_email_rejected(self, api):
        self.client.post(reverse('contact'),{'name':'Test','email':'invalid','subject':'Test','message':'Synthetic message'})
        self.assertEqual(Contact.objects.count(),0); api.return_value.send_transac_email.assert_not_called()
