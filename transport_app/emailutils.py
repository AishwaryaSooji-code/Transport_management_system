# emailutils.py
from django.core.mail import EmailMessage
from .pdf_utils import generate_epass_pdf  # Your existing PDF generator
import os
from django.conf import settings
from .models import EnrollmentRequest

def send_epass_email(employee):
    """
    Send e-pass email with PDF attachment using your PDF generator
    """
    try:
        print(f"📧 Sending email to: {employee.email}")
        
        # Generate pass number if not exists (EP format)
        if employee.status  == "accepted":
          if not employee.pass_no:
            employee.pass_no = f"EPASS{employee.id:03d}"  # Format: EP001, EP002, etc.
            employee.save()
            print(f"✅ Generated pass number: {employee.pass_no}")
        
        # Generate PDF using YOUR existing function
        pdf_path = generate_epass_pdf(employee)
        print(f"✅ PDF generated: {pdf_path}")
        
        # Email subject
        subject = "Your Transport E-Pass - AEQUS Transport Department"
        
        # Email body (plain text) - exactly like your screenshot
        body = f"""
Aequs Transport Department

Dear {employee.name},

Your transport enrollment request has been approved.

Please find your Transport e-Pass attached below.
You can download and save this pass for onboarding and future verification.

Regards,
Aequus Transport Team
"""
        
        # Create email
        email = EmailMessage(
            subject=subject,
            body=body,
            from_email="techwme19@gmail.com",  # Your sending email
            to=[employee.email],  # Employee receiving email
        )
        
        # Attach the PDF file
        email.attach_file(pdf_path)
        
        # Send email
        email.send(fail_silently=False)
        print(f"✅ Email sent successfully to {employee.email}")
        print(f"✅ Pass No: {employee.pass_no}")
        
        return True
        
    except Exception as e:
        print(f"❌ Error sending email: {str(e)}")
        import traceback
        traceback.print_exc()
        return False