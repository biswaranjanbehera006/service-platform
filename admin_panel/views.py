from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q, Count, Sum
from django.db.models.functions import TruncDate
from django.conf import settings
from decimal import Decimal
from django.db import transaction
from django.db.models.deletion import ProtectedError
from django.utils import timezone
from datetime import timedelta
from django.http import Http404, HttpResponseForbidden
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.cache import never_cache
import cloudinary.utils

from users.models import User
from providers.models import Provider, ProviderApplication
from bookings.models import Booking
from services.models import Category, Service
from services.forms import CategoryForm, ServiceForm
from contact.models import Contact


# =====================================================
# 🔐 ADMIN CHECK
# =====================================================
def is_admin(user):

    return user.is_authenticated and user.is_active and (

        user.is_superuser or

        user.role == 'admin'
    )


# =====================================================
# 🚫 NOT AUTHORIZED
# =====================================================
def not_authorized(request):

    return render(

        request,

        'admin_panel/not_authorized.html',

        {
            'message': "Access Denied 🚫",

            'reason': "You do not have admin privileges."
        }, status=403
    )


# =====================================================
# 📊 ADMIN DASHBOARD
# =====================================================
@login_required
def admin_dashboard(request):

    if not is_admin(request.user):

        return not_authorized(request)

    # =========================================
    # MAIN COUNTS
    # =========================================
    total_users = User.objects.count()

    total_providers = Provider.objects.count()

    total_bookings = Booking.objects.count()

    pending_providers = ProviderApplication.objects.filter(
        status='pending'
    ).count()

    total_contacts = Contact.objects.count()

    # =========================================
    # COMPLETED BOOKINGS
    # =========================================
    completed_jobs = Booking.objects.filter(
        status='completed'
    ).count()

    # =========================================
    # ACTIVE PROVIDERS
    # =========================================
    active_providers = Provider.objects.filter(
        user__is_active=True
    ).count()

    # =========================================
    # TOTAL REVENUE
    # =========================================
    successful_payments = Booking.objects.filter(
        payment_status='success'
    ).count()

    total_revenue = Booking.objects.filter(is_paid=True, payment_status='success').aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    successful_payments = Booking.objects.filter(is_paid=True, payment_status='success').count()

    # =========================================
    # WEEKLY ANALYTICS
    # =========================================
    today = timezone.localdate()
    start = today - timedelta(days=6)
    daily = dict(Booking.objects.filter(created_at__date__range=(start, today))
                 .annotate(day=TruncDate('created_at')).values('day')
                 .annotate(total=Count('pk')).values_list('day', 'total'))
    days = [start + timedelta(days=i) for i in range(7)]
    labels = [day.strftime('%d %b') for day in days]
    booking_data = [daily.get(day, 0) for day in days]

    # =========================================
    # RECENT BOOKINGS
    # =========================================
    recent_bookings = Booking.objects.select_related(

        'user',

        'service'

    ).order_by('-created_at')[:5]

    # =========================================
    # RECENT CONTACTS
    # =========================================
    recent_contacts = Contact.objects.all().order_by(
        '-created_at'
    )[:5]

    # =========================================
    # CONTEXT
    # =========================================
    recent_activity = [
        {'title': 'Booking #' + str(b.pk), 'detail': b.service.name + ' — ' + b.get_status_display(), 'time': b.created_at, 'icon': 'bi-calendar-check-fill', 'color': 'bg-green'}
        for b in recent_bookings
    ] + [
        {'title': 'Contact message', 'detail': c.subject, 'time': c.created_at, 'icon': 'bi-envelope-fill', 'color': 'bg-red'}
        for c in recent_contacts
    ]
    recent_activity.sort(key=lambda item: item['time'], reverse=True)

    context = {

        # COUNTS
        'total_users': total_users,

        'total_providers': total_providers,

        'total_bookings': total_bookings,

        'pending_providers': pending_providers,

        'total_contacts': total_contacts,

        # ANALYTICS
        'completed_jobs': completed_jobs,

        'active_providers': active_providers,

        'total_revenue': total_revenue,
        'test_mode': getattr(settings, 'RAZORPAY_KEY_ID', '').startswith('rzp_test_'),
        'successful_payments': successful_payments,
        'total_categories': Category.objects.count(),
        'total_services': Service.objects.count(),
        'recent_activity': recent_activity[:5],

        # CHART
        'chart_labels': labels,

        'chart_data': booking_data,

        # RECENT
        'recent_bookings': recent_bookings,

        'recent_contacts': recent_contacts,
    }

    return render(

        request,

        'admin_panel/dashboard.html',

        context
    )


# =====================================================
# 💬 USER CONTACTS
# =====================================================
@login_required
def user_contacts(request):

    if not is_admin(request.user):

        return not_authorized(request)

    contacts = Contact.objects.all().order_by(
        '-created_at'
    )

    # =========================================
    # SEARCH
    # =========================================
    query = request.GET.get('q', '').strip()

    if query:

        contacts = contacts.filter(

            Q(name__icontains=query) |

            Q(email__icontains=query) |

            Q(subject__icontains=query)
        )

    # =========================================
    # DATE FILTER
    # =========================================
    date = request.GET.get('date', '')

    if date:

        contacts = contacts.filter(
            created_at__date=date
        )

    # =========================================
    # CONTEXT
    # =========================================
    context = {

        'contacts': contacts,

        'query': query,

        'date': date,
    }

    return render(

        request,

        'admin_panel/user_contacts.html',

        context
    )


# =====================================================
# 📋 PROVIDER REQUESTS
# =====================================================
@login_required
def provider_requests(request):

    if not is_admin(request.user):

        return not_authorized(request)

    applications = ProviderApplication.objects.all().order_by(
        '-created_at'
    )

    # SEARCH
    search_query = request.GET.get('q', '').strip()

    if search_query:

        applications = applications.filter(

            Q(user__username__icontains=search_query) |

            Q(user__email__icontains=search_query)
        )

    # FILTER
    status = request.GET.get('status')

    if status in ['pending', 'approved', 'rejected']:

        applications = applications.filter(
            status=status
        )

    return render(

        request,

        'admin_panel/provider_requests.html',

        {
            'applications': applications,

            'search_query': search_query,

            'status': status,
            'pending_count': ProviderApplication.objects.filter(
                status='pending'
            ).count(),
            'approved_count': ProviderApplication.objects.filter(
                status='approved'
            ).count()
        }
    )


# =====================================================
# ✅ APPROVE PROVIDER
# =====================================================
@login_required
def approve_provider(request, id):

    if not is_admin(request.user):

        return not_authorized(request)

    application = get_object_or_404(

        ProviderApplication,

        id=id
    )

    if application.status == 'approved':

        messages.warning(

            request,

            "Already approved."
        )

        return redirect(
            'provider_requests'
        )

    application.status = 'approved'

    application.save()


    

    provider, created = Provider.objects.get_or_create(
        user=application.user
    )

    provider.services.set(
        application.services.all()
    )

    messages.success(

        request,

        f"✅ {application.user.username} approved"
    )

    return redirect(
        'provider_requests'
    )


# =====================================================
# ❌ REJECT PROVIDER
# =====================================================
@login_required
def reject_provider(request, id):

    if not is_admin(request.user):

        return not_authorized(request)

    application = get_object_or_404(

        ProviderApplication,

        id=id
    )

    if application.status == 'rejected':

        messages.warning(

            request,

            "Already rejected."
        )

        return redirect(
            'provider_requests'
        )

    application.status = 'rejected'

    application.save()

    messages.error(

        request,

        f"❌ {application.user.username} rejected"
    )

    return redirect(
        'provider_requests'
    )


# =====================================================
# 👤 MANAGE USERS
# =====================================================
@login_required
def manage_users(request):

    if not is_admin(request.user):

        return not_authorized(request)

    users = User.objects.all().order_by('-id')

    query = request.GET.get('q')

    if query:

        users = users.filter(

            Q(username__icontains=query) |

            Q(email__icontains=query)
        )

    return render(

        request,

        'admin_panel/users.html',

        {
            'users': users,
            'active_users': users.filter(is_active=True).count(),
            'blocked_users': users.filter(is_active=False).count(),
            'admin_users': users.filter(role='admin').count(),
            'query': query or ''
        }
    )


# =====================================================
# 🔄 TOGGLE USER
# =====================================================
@login_required
def toggle_user(request, id):

    if not is_admin(request.user):

        return not_authorized(request)

    user = get_object_or_404(

        User,

        id=id
    )

    if user == request.user:

        messages.warning(

            request,

            "⚠️ You cannot block yourself."
        )

        return redirect(
            'manage_users'
        )

    user.is_active = not user.is_active

    user.save()

    messages.success(

        request,

        "User status updated ✅"
    )

    return redirect(
        'manage_users'
    )


# =====================================================
# ❌ DELETE USER
# =====================================================
@login_required
def delete_user(request, id):

    if not is_admin(request.user):

        return not_authorized(request)

    user = get_object_or_404(

        User,

        id=id
    )

    if user == request.user:

        messages.error(

            request,

            "❌ Cannot delete yourself."
        )

        return redirect(
            'manage_users'
        )

    user.delete()

    messages.error(

        request,

        "User deleted ❌"
    )

    return redirect(
        'manage_users'
    )


# =====================================================
# 👨‍🔧 MANAGE PROVIDERS
# =====================================================
@login_required
def manage_providers(request):

    if not is_admin(request.user):

        return not_authorized(request)

    providers = Provider.objects.select_related(
        'user'
    ).all().order_by('-rating')

    query = request.GET.get('q')

    if query:

        providers = providers.filter(

            Q(user__username__icontains=query) |

            Q(user__email__icontains=query)
        )

    return render(

        request,

        'admin_panel/providers.html',

        {
            'providers': providers,
            'active_providers': Provider.objects.filter(
                user__is_active=True
            ).count(),
            'blocked_providers': Provider.objects.filter(
                user__is_active=False
            ).count()
        }
    )


# =====================================================
# 🔄 TOGGLE PROVIDER
# =====================================================
@login_required
def toggle_provider(request, id):

    if not is_admin(request.user):

        return not_authorized(request)

    provider = get_object_or_404(

        Provider,

        id=id
    )

    provider.user.is_active = not provider.user.is_active

    provider.user.save()

    messages.success(

        request,

        "Provider status updated ✅"
    )

    return redirect(
        'manage_providers'
    )


# =====================================================
# ❌ DELETE PROVIDER
# =====================================================
@login_required
def delete_provider(request, id):

    if not is_admin(request.user):

        return not_authorized(request)

    provider = get_object_or_404(

        Provider,

        id=id
    )

    provider.user.delete()

    provider.delete()

    messages.error(

        request,

        "Provider deleted ❌"
    )

    return redirect(
        'manage_providers'
    )


# =====================================================
# ⭐ PROVIDER REVIEWS
# =====================================================
@login_required
def provider_reviews(request, id):

    if not is_admin(request.user):

        return not_authorized(request)

    provider = get_object_or_404(

        Provider,

        id=id
    )

    reviews = Booking.objects.filter(

        provider=provider,

        rating__isnull=False

    ).order_by('-created_at')

    return render(

        request,

        'admin_panel/provider_reviews.html',

        {
            'provider': provider,

            'reviews': reviews
        }
    )


# =====================================================
# SERVICE MANAGEMENT
# =====================================================
def redirect_to_services(request):
    from django.urls import reverse

    url = reverse('manage_services')

    if request.GET.get('from') == 'categories':
        url += '?from=categories'

    return redirect(url)


@login_required
@require_GET
def manage_services(request):
    if not request.user.is_active or not is_admin(request.user):
        return HttpResponseForbidden("Access denied.")
    all_services = Service.objects.all()
    services = all_services.select_related('category').annotate(provider_count=Count('providers')).order_by('name', 'pk')
    query = request.GET.get('q', '').strip()
    category = request.GET.get('category', '')
    status = request.GET.get('status', '')
    if query:
        services = services.filter(Q(name__icontains=query) | Q(description__icontains=query))
    if category.isdecimal() and len(category) <= 10:
        services = services.filter(category_id=int(category))
    if status in ('active', 'inactive'):
        services = services.filter(is_active=(status == 'active'))
    return render(request, 'admin_panel/services.html', {
        'services': services, 'categories': Category.objects.order_by('name'),
        'query': query, 'selected_category': category, 'selected_status': status,
        'total_services': all_services.count(),
        'active_services': all_services.filter(is_active=True).count(),
        'total_providers': Provider.objects.count(),
    })


@login_required
def add_service(request):
    if not request.user.is_active or not is_admin(request.user):
        return HttpResponseForbidden("Access denied.")
    if request.method == 'POST':
        form = ServiceForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, 'Service added successfully.')
            return redirect_to_services(request)
    elif request.method == 'GET':
        form = ServiceForm(initial={'is_active': True})
    else:
        from django.http import HttpResponseNotAllowed
        return HttpResponseNotAllowed(['GET', 'POST'])
    return render(request, 'admin_panel/add_service.html', {'form': form})


@login_required
@require_POST
def edit_service(request, id):
    if not request.user.is_active or not is_admin(request.user):
        return HttpResponseForbidden("Access denied.")
    service = get_object_or_404(Service, id=id)
    form = ServiceForm(request.POST, request.FILES, instance=service)
    if form.is_valid():
        form.save()
        messages.success(request, 'Service updated successfully.')
    else:
        for field, errors in form.errors.items():
            for error in errors:
                messages.error(request, f'{field}: {error}')
    return redirect_to_services(request)


@login_required
@require_POST
def delete_service(request, id):
    if not request.user.is_active or not is_admin(request.user):
        return HttpResponseForbidden("Access denied.")
    try:
        with transaction.atomic():
            service = get_object_or_404(Service.objects.select_for_update(), id=id)
            if (service.service_bookings.exists() or service.providers.exists()
                    or service.applications.exists()):
                messages.error(request, 'Service is in use. Deactivate it instead.')
                return redirect_to_services(request)
            service.delete()
    except ProtectedError:
        messages.error(request, 'Service has protected records. Deactivate it instead.')
    else:
        messages.success(request, 'Service deleted successfully.')
    return redirect_to_services(request)


# =====================================================
# 📦 MANAGE BOOKINGS
# =====================================================
@login_required
def manage_bookings(request):

    if not is_admin(request.user):

        return not_authorized(request)

    bookings = Booking.objects.select_related(

        'user',

        'service',

        'provider__user'

    ).order_by('-created_at')

    # =========================================
    # SEARCH
    # =========================================
    query = request.GET.get('q', '').strip()

    if query:

        bookings = bookings.filter(

            Q(user__username__icontains=query) |

            Q(service__name__icontains=query)
        )

    # =========================================
    # STATUS FILTER
    # =========================================
    status = request.GET.get('status', '')

    if status in ('pending', 'accepted', 'completed', 'cancelled', 'rejected'):

        bookings = bookings.filter(
            status=status
        )

    # =========================================
    # ANALYTICS
    # =========================================
    total_bookings = bookings.count()

    completed_bookings = bookings.filter(
        status='completed'
    ).count()

    pending_bookings = bookings.filter(
        status='pending'
    ).count()

    payment = request.GET.get('payment', '')
    if payment == 'success':
        bookings = bookings.filter(is_paid=True, payment_status='success')
    elif payment == 'failed':
        bookings = bookings.filter(payment_status='failed')
    elif payment == 'pending':
        bookings = bookings.filter(payment_status='pending')
    total_bookings = bookings.count()
    completed_bookings = bookings.filter(status='completed').count()
    pending_bookings = bookings.filter(status='pending').count()
    total_revenue = bookings.filter(is_paid=True, payment_status='success').aggregate(total=Sum('amount'))['total'] or Decimal('0.00')

    # =========================================
    # CONTEXT
    # =========================================
    context = {

        'bookings': bookings,

        'query': query,

        'status': status,

        'total_bookings': total_bookings,

        'completed_bookings': completed_bookings,

        'pending_bookings': pending_bookings,

        'total_revenue': total_revenue,
        'payment': payment,
        'test_mode': getattr(settings, 'RAZORPAY_KEY_ID', '').startswith('rzp_test_'),
    }

    return render(

        request,

        'admin_panel/bookings.html',

        context
    )

# =====================================================
# SECURE PROVIDER DOCUMENT ACCESS
# =====================================================
@login_required
@require_GET
@never_cache
def secure_provider_document(request, id, document):
    if not request.user.is_active or not is_admin(request.user):
        return HttpResponseForbidden("Access denied.")

    allowed_documents = {
        'aadhar_card', 'passport_photo', 'cv', 'driving_license',
    }
    if document not in allowed_documents:
        raise Http404("Invalid document.")

    application = get_object_or_404(ProviderApplication, id=id)
    asset = getattr(application, document, None)
    if not asset or not asset.public_id:
        raise Http404("Document not found.")
    if asset.type != 'authenticated':
        return HttpResponseForbidden("Document storage is not secure.")

    secure_url = cloudinary.utils.private_download_url(
        asset.public_id,
        asset.format or '',
        resource_type=asset.resource_type,
        type='authenticated',
        expires_at=int((timezone.now() + timedelta(minutes=5)).timestamp())
    )
    response = redirect(secure_url)
    response['Referrer-Policy'] = 'no-referrer'
    return response


# =====================================================
# CATEGORY MANAGEMENT
# =====================================================
@login_required
@require_GET
def manage_categories(request):
    if not request.user.is_active or not is_admin(request.user):
        return HttpResponseForbidden("Access denied.")
    categories = Category.objects.annotate(
        service_count=Count('services')
    ).order_by('name')
    return render(request, 'admin_panel/categories.html', {
        'categories': categories,
        'form': CategoryForm(),
        'total_categories': categories.count(),
        'total_services': Service.objects.count(),
    })


@login_required
@require_POST
def add_category(request):
    if not request.user.is_active or not is_admin(request.user):
        return HttpResponseForbidden("Access denied.")
    form = CategoryForm(request.POST)
    if form.is_valid():
        form.save()
        messages.success(request, "Category created successfully.")
    else:
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
    return redirect('manage_categories')


@login_required
@require_POST
def edit_category(request, id):
    if not request.user.is_active or not is_admin(request.user):
        return HttpResponseForbidden("Access denied.")
    category = get_object_or_404(Category, id=id)
    form = CategoryForm(request.POST, instance=category)
    if form.is_valid():
        form.save()
        messages.success(request, "Category updated successfully.")
    else:
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
    return redirect('manage_categories')


@login_required
@require_POST
def delete_category(request, id):
    if not request.user.is_active or not is_admin(request.user):
        return HttpResponseForbidden("Access denied.")
    with transaction.atomic():
        category = get_object_or_404(
            Category.objects.select_for_update(), id=id
        )
        if category.services.exists():
            messages.error(request, "Cannot delete a category containing services.")
            return redirect('manage_categories')
        category.delete()
    messages.success(request, "Category deleted successfully.")
    return redirect('manage_categories')
