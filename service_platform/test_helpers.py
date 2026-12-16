from unittest.mock import patch
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import timedelta
from services.models import Category, Service
from providers.models import Provider, ProviderApplication
from bookings.models import Booking

class SafeCase(TestCase):
    def setUp(self):
        super().setUp()
        from django.db import connection
        self.assertEqual(connection.vendor, 'sqlite')
        db_name = str(connection.settings_dict["NAME"])
        self.assertTrue(
            db_name == ":memory:"
            or (
                db_name.startswith("file:memorydb_")
                and "mode=memory" in db_name
            ),
            "Unsafe test database configuration."
        )
        for target in ['socket.socket.connect', 'socket.socket.connect_ex']:
            p = patch(target, side_effect=AssertionError('External network blocked in tests'))
            p.start(); self.addCleanup(p.stop)
    def user(self, name='customer', role='customer'):
        return get_user_model().objects.create_user(username=name, email=name+'@example.invalid', password='Example-pass-928!', role=role, is_email_verified=True)
    def service(self, name='Repair', active=True):
        category, _ = Category.objects.get_or_create(name='Repairs')
        return Service.objects.create(category=category, name=name, price=499, is_active=active)
    def provider(self, service):
        user = self.user('worker', 'provider')
        ProviderApplication.objects.create(user=user, status='approved')
        p = Provider.objects.create(user=user)
        p.services.add(service)
        return p
    def booking(self, user, service, **kwargs):
        return Booking.objects.create(user=user, service=service, date=timezone.localdate()+timedelta(days=2), time='12:00', phone='0000000000', address='Synthetic test address', amount=499, **kwargs)
