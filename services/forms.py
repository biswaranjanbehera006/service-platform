from django import forms
from .models import Category, Service


# =========================================
# CATEGORY FORM
# =========================================
class CategoryForm(forms.ModelForm):

    class Meta:
        model = Category

        fields = ['name']

        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter category name'
            }),
        }

    def clean_name(self):

        name = self.cleaned_data['name'].strip()

        if len(name) < 3:
            raise forms.ValidationError(
                "Category name must contain at least 3 characters."
            )

        categories = Category.objects.filter(
            name__iexact=name
        )

        if self.instance.pk:
            categories = categories.exclude(
                pk=self.instance.pk
            )

        if categories.exists():
            raise forms.ValidationError(
                "This category already exists."
            )

        return name


# =========================================
# SERVICE FORM
# =========================================
class ServiceForm(forms.ModelForm):

    class Meta:
        model = Service

        fields = [
            'category',
            'name',
            'description',
            'price',
            'image',
            'is_active'
        ]

        widgets = {
            'category': forms.Select(attrs={
                'class': 'form-select'
            }),

            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter service name'
            }),

            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 5,
                'placeholder': 'Enter service description'
            }),

            'price': forms.NumberInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter service price',
                'min': '0.01',
                'step': '0.01'
            }),

            'image': forms.ClearableFileInput(attrs={
                'class': 'form-control',
                'accept': 'image/*'
            }),

            'is_active': forms.CheckboxInput(attrs={
                'class': 'form-check-input'
            }),
        }

    # SERVICE NAME VALIDATION
    def clean_name(self):

        name = self.cleaned_data['name'].strip()

        if len(name) < 3:
            raise forms.ValidationError(
                "Service name is too short."
            )

        category = self.cleaned_data.get('category')

        services = Service.objects.filter(
            category=category,
            name__iexact=name
        )

        if self.instance.pk:
            services = services.exclude(
                pk=self.instance.pk
            )

        if services.exists():
            raise forms.ValidationError(
                "This service already exists in this category."
            )

        return name

    # PRICE VALIDATION
    def clean_price(self):

        price = self.cleaned_data['price']

        if price <= 0:
            raise forms.ValidationError(
                "Price must be greater than 0."
            )

        return price
