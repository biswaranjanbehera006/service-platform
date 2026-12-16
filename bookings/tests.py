from service_platform.test_helpers import SafeCase
from .forms import BookingForm
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta
from unittest.mock import patch

class BookingTests(SafeCase):
    def setUp(self):
        super().setUp(); self.s=self.service(); self.p=self.provider(self.s); self.u=self.user(); self.b=self.booking(self.u,self.s,razorpay_order_id='order_test'); self.client.force_login(self.u)
    def test_past_date(self):
        f=BookingForm({'service':self.s.pk,'date':timezone.localdate()-timedelta(days=1),'time':'12:00','phone':'0000000000','address':'Synthetic test address'}); self.assertIn('date',f.errors)
    def test_inactive_service(self):
        self.s.is_active=False; self.s.save(); self.assertNotIn(self.s,BookingForm().fields['service'].queryset)
    def test_other_customer_payment_denied(self):
        self.client.force_login(self.user('other')); self.assertEqual(self.client.post(reverse('verify_payment',args=[self.b.pk])).status_code,404)
    def test_payment_get_denied(self):
        self.assertEqual(self.client.get(reverse('verify_payment',args=[self.b.pk])).status_code,405)
    @patch('bookings.views.client')
    def test_recovery_success_and_repeat(self, api):
        api.order.fetch.return_value={'id':'order_test','amount':49900,'currency':'INR','status':'paid','amount_paid':49900,'amount_due':0}
        payment={'id':'pay_test','order_id':'order_test','amount':49900,'currency':'INR','status':'captured','captured':True,'amount_refunded':0}
        api.order.payments.return_value={'items':[payment]}; api.payment.fetch.return_value=payment
        with patch('bookings.views.send_booking_email') as email:
            with self.captureOnCommitCallbacks(execute=True): self.client.post(reverse('verify_payment',args=[self.b.pk]))
            self.b.refresh_from_db(); self.assertTrue(self.b.is_paid); self.assertEqual(self.b.provider_id,self.p.pk); self.assertEqual(self.b.razorpay_payment_id,'pay_test'); self.assertEqual(email.call_count,2)
            with self.captureOnCommitCallbacks(execute=True): self.client.post(reverse('verify_payment',args=[self.b.pk]))
            self.assertEqual(email.call_count,2); api.payment.fetch.assert_called_once()
    @patch('bookings.views.client')
    def test_wrong_amount_not_confirmed(self, api):
        api.order.fetch.return_value={'id':'order_test','amount':1,'currency':'INR','status':'paid','amount_paid':1,'amount_due':0}
        self.client.post(reverse('verify_payment',args=[self.b.pk])); self.b.refresh_from_db(); self.assertFalse(self.b.is_paid)
    def test_cancel_get_does_not_mutate(self):
        self.client.get(reverse('cancel_booking',args=[self.b.pk])); self.b.refresh_from_db(); self.assertEqual(self.b.status,'pending')
    def test_provider_get_does_not_mutate(self):
        self.b.provider=self.p; self.b.is_paid=True; self.b.payment_status='success'; self.b.save(); self.client.force_login(self.p.user)
        with patch('bookings.views.send_booking_email'): self.client.get(reverse('accept_booking',args=[self.b.pk]))
        self.b.refresh_from_db(); self.assertEqual(self.b.status,'pending')
    def test_invalid_rating_rejected(self):
        self.b.provider=self.p; self.b.status='completed'; self.b.is_paid=True; self.b.payment_status='success'; self.b.save()
        self.client.post(reverse('rate_booking',args=[self.b.pk]),{'rating':99,'review':'Test'}); self.b.refresh_from_db(); self.assertIsNone(self.b.rating)
