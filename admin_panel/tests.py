from service_platform.test_helpers import SafeCase
from django.urls import reverse
from services.models import Category

class AdminTests(SafeCase):
    def test_customer_denied(self):
        self.client.force_login(self.user())
        for name in ('admin_dashboard','manage_categories','manage_services','manage_bookings'):
            with self.subTest(name=name): self.assertEqual(self.client.get(reverse(name)).status_code,403)
    def test_anonymous_redirect(self):
        self.assertEqual(self.client.get(reverse('admin_dashboard')).status_code,302)
    def test_category_creation(self):
        self.client.force_login(self.user('manager','admin')); self.client.post(reverse('add_category'),{'name':'New category'}); self.assertTrue(Category.objects.filter(name='New category').exists())
    def test_category_delete_get_denied(self):
        self.client.force_login(self.user('manager','admin')); c=Category.objects.create(name='Temporary'); self.assertEqual(self.client.get(reverse('delete_category',args=[c.pk])).status_code,405); self.assertTrue(Category.objects.filter(pk=c.pk).exists())
    def test_nonempty_category_protected(self):
        self.client.force_login(self.user('manager','admin')); s=self.service(); self.client.post(reverse('delete_category',args=[s.category_id])); self.assertTrue(Category.objects.filter(pk=s.category_id).exists())
