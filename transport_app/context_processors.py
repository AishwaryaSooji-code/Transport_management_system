from .models import EnrollmentRequest, EmployeeUser, ExitRequest

def navbar_enrollment_status(request):
    accepted_enrollment = None

    if request.session.get("employee_id"):
        emp_user = EmployeeUser.objects.filter(id=request.session["employee_id"]).first()

        if emp_user:
            accepted_enrollment = EnrollmentRequest.objects.filter(
                contact_no=emp_user.phone,
                status="Accepted"
            ).order_by("-id").first()

            # ✅ If exit approved, treat as no enrollment
            if accepted_enrollment:
                exit_approved = ExitRequest.objects.filter(
                    enrollment=accepted_enrollment,
                    status="Accepted"
                ).exists()

                if exit_approved:
                    accepted_enrollment = None

    return {
        "navbar_enrollment": accepted_enrollment
    }