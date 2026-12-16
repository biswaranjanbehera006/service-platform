from django.shortcuts import render, redirect
from django.contrib import messages
from django.conf import settings

import sib_api_v3_sdk

from .models import Contact
from django.forms import modelform_factory
from django.utils.html import escape

ContactForm = modelform_factory(Contact, fields=("name", "email", "subject", "message"))


# =====================================================
# 📩 CONTACT PAGE
# =====================================================
def contact_page(request):

    # =========================================
    # FORM SUBMIT
    # =========================================
    if request.method == 'POST':

        form = ContactForm(request.POST)
        if not form.is_valid():
            for errors in form.errors.values():
                for error in errors:
                    messages.error(request, error)
            return render(request, 'services/contact.html', {'form': form})
        contact = form.save()
        name, email, subject, message = (contact.name, contact.email, contact.subject, contact.message)

        # =========================================
        # SEND EMAIL USING BREVO API
        # =========================================
        try:

            configuration = sib_api_v3_sdk.Configuration()

            configuration.api_key['api-key'] = settings.BREVO_API_KEY

            api_instance = sib_api_v3_sdk.TransactionalEmailsApi(
                sib_api_v3_sdk.ApiClient(configuration)
            )

            email_subject = f"📩 New Contact Message - {subject}"

            html_content = f"""
            <h2>New Contact Message</h2>

            <p><strong>Name:</strong> {escape(name)}</p>

            <p><strong>Email:</strong> {escape(email)}</p>

            <p><strong>Subject:</strong> {escape(subject)}</p>

            <p><strong>Message:</strong></p>

            <p>{escape(message)}</p>

            <hr>

            <p>Sent From ServiceHub Contact Page</p>
            """

            sender = {
                "name": "ServiceHub",
                "email": settings.DEFAULT_FROM_EMAIL
            }

            to = [
                {
                    "email": settings.ADMIN_RECEIVER_EMAIL,
                    "name": "Admin"
                }
            ]

            send_smtp_email = sib_api_v3_sdk.SendSmtpEmail(

                to=to,

                sender=sender,

                subject=email_subject,

                html_content=html_content
            )

            api_instance.send_transac_email(
                send_smtp_email
            )

            print("✅ EMAIL SENT SUCCESSFULLY")

        except Exception as e:

            print("❌ EMAIL ERROR:", e)

        # =========================================
        # SUCCESS MESSAGE
        # =========================================
        messages.success(

            request,

            "✅ Your message has been sent successfully!"
        )

        return redirect(
            'contact'
        )

    # =========================================
    # GET REQUEST
    # =========================================
    return render(

        request,

        'services/contact.html'
    )
