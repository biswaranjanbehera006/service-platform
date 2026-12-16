from service_platform.test_helpers import SafeCase
from .forms import CategoryForm, ServiceForm
from django.urls import reverse
from django.db.models import ProtectedError

class ServiceTests(SafeCase):
    def test_duplicate_category(self):
        self.service(); self.assertFalse(CategoryForm({'name':'repairs'}).is_valid())
    def test_short_category(self):
        self.assertFalse(CategoryForm({'name':'ab'}).is_valid())
    def test_negative_price(self):
        s=self.service(); f=ServiceForm({'category':s.category_id,'name':'Another repair','price':-1,'is_active':True}); self.assertIn('price',f.errors)
    def test_duplicate_service(self):
        s=self.service(); f=ServiceForm({'category':s.category_id,'name':'repair','price':10,'is_active':True}); self.assertIn('name',f.errors)
    def test_booked_service_protected(self):
        s=self.service(); self.booking(self.user(),s)
        with self.assertRaises(ProtectedError): s.delete()
    def test_public_catalog_excludes_inactive(self):
        s=self.service(active=False); r=self.client.get(reverse('services_page')); self.assertNotIn(s,r.context['services'])
