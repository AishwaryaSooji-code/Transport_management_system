from django.core.mail import send_mail
from django.conf import settings
from django.contrib.messages import get_messages
from django.contrib import messages
from django.core.mail import EmailMessage 


def send_accept_info_email_with_error(req):
    try:
        subject = "Bus Enrollment Accepted"

        bus_name = req.bus.route_name if req.bus else "N/A"
        stop_name = req.stop.stop_name if req.stop else "N/A"
        effective_date = req.effective_date if req.effective_date else "N/A"

        message = f"""
Dear {req.name},

Your bus enrollment request has been ACCEPTED.

Route Assigned: {bus_name}
Stop Assigned: {stop_name}

Pass No: {req.pass_no}

Effective From: {effective_date}

Please collect your bus pass from the Admin Office on {effective_date}.

Regards,
Transport Team
        """

        send_mail(
            subject,
            message,
            settings.DEFAULT_FROM_EMAIL,
            [req.email],
            fail_silently=False
        )

        return True, None

    except Exception as e:
        return False, str(e)
    
    
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

def send_merge_email(employee, old_bus, new_bus, effective_date):

    subject = "Important: Bus Route Updated"
    from_email = settings.EMAIL_HOST_USER
    to = [employee.email]

    html_content = render_to_string("merge_email.html", {
        "employee": employee,
        "source_bus": old_bus,
        "target_bus": new_bus,
        "effective_date": effective_date
    })

    msg = EmailMultiAlternatives(subject, "", from_email, to)
    msg.attach_alternative(html_content, "text/html")
    msg.send(fail_silently=False)
    
    
    
    
    
    
def send_change_approved_email(enrollment, change_request):
    """
    Send email notification when change request is approved
    """
    try:
        subject = f"Your Change Request has been Approved - AEQUS Transport"
        
        body = f"""
Aequs Transport Department

Dear {enrollment.name},

Your {'Bus' if change_request.change_type == 'bus' else 'Entity'} change request has been approved.

{'Your bus and stop have been updated.' if change_request.change_type == 'bus' else 'Your entity has been updated.'}

Updated Details:
- {'Bus: ' + str(enrollment.bus) if change_request.change_type == 'bus' else 'Entity: ' + enrollment.entity}
- Stop: {enrollment.stop.stop_name if enrollment.stop else 'N/A'}

If you have any questions, please contact the Transport Team.

Regards,
Aequs Transport Team
"""
        
        msg = EmailMessage(
            subject=subject,
            body=body,
            from_email='Transport@aequs.com',
            to=[enrollment.email],
        )
        
        msg.send(fail_silently=False)
        return True, None
        
    except Exception as e:
        print(f"Error sending change approval email: {e}")
        return False, str(e)
    
    
from smtplib import SMTPRecipientsRefused, SMTPAuthenticationError, SMTPException
from django.core.mail import EmailMessage

def send_reject_email_with_error(enrollment_request):
    """
    Send rejection email
    Returns (success, error_message)
    """
    try:
        print("🔍 [DEBUG] Sending REJECT email")

        subject = "Bus Enrollment Request Rejected"

        body = f"""
Aequs Transport Department

Dear {enrollment_request.name},

Your transport enrollment request has been rejected.

You may update your details and apply again.

For assistance, please contact the Transport Team:
Email: transport@aequs.com
Phone: +91-XXXXXXXXXX

Regards,
Aequs Transport Team
"""

        msg = EmailMessage(
            subject=subject,
            body=body,
            from_email='Transport@aequs.com',
            to=[enrollment_request.email],
        )

        msg.send(fail_silently=False)

        print("✅ [DEBUG] Reject email sent successfully")
        return True, None

    except SMTPRecipientsRefused as e:
        error_msg = str(e)
        print(f"❌ [DEBUG] SMTPRecipientsRefused: {error_msg}")
        return False, error_msg

    except SMTPAuthenticationError as e:
        error_msg = f"Auth error: {str(e)}"
        print(f"❌ [DEBUG] {error_msg}")
        return False, error_msg

    except SMTPException as e:
        error_msg = f"SMTP error: {str(e)}"
        print(f"❌ [DEBUG] {error_msg}")
        return False, error_msg

    except Exception as e:
        error_msg = f"Unexpected error: {str(e)}"
        print(f"❌ [DEBUG] {error_msg}")
        return False, error_msg