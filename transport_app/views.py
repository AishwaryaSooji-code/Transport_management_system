import os
import csv
import json
import socket
import openpyxl

from calendar import monthrange
from datetime import datetime, date, timedelta

from smtplib import SMTPException, SMTPAuthenticationError, SMTPConnectError, SMTPRecipientsRefused

from openpyxl import Workbook
from .models import ChangeRequest

from django.conf import settings
from django.http import HttpResponse, JsonResponse, HttpResponseForbidden
from django.shortcuts import render, redirect, get_object_or_404
from django.template.loader import render_to_string
from django.contrib import messages
from django.contrib.auth import logout, authenticate, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.auth.hashers import make_password, check_password
from django.contrib.admin.views.decorators import staff_member_required
from django.core.mail import EmailMultiAlternatives, EmailMessage
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q, Count, Value, Prefetch
from django.db.models.functions import Concat
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .forms import BusForm
from .models import (
    Stop,
    EnrollmentRequest,
    ExitRequest,
    ActionLog,
    AdminUser,
    ChangeRequest,
    EmployeeUser,
    Bus,
    BusMergeLog
)
from .utils import save_or_update_enrollment_to_excel
from .emails import (
    send_accept_info_email_with_error,
    send_change_approved_email,
    send_reject_email_with_error,
    send_merge_email
)
from .emailutils import send_epass_email

import random
from django.shortcuts import render, redirect
from django.contrib import messages
from django.core.mail import send_mail
from django.conf import settings
from django.contrib.auth.hashers import make_password
from .models import EmployeeUser, PasswordResetOTP


def register(request):
    return render(request, "register.html")


def buses(request):
    buses = Bus.objects.filter(status='Active').select_related('stop').order_by('bus_no')
    return render(request, 'buses.html', {'buses': buses})


def buspass_template(request):
    return render(request, 'buspass_template.html')


def enroll(request):
    buses = Bus.objects.filter(is_active=True, is_deleted=False)
    employee_data = None
    existing_enrollment = None
    pending_enrollment = None
    pending_change_request = None
    mode = request.GET.get("mode", "enroll")

    auto_filled_name = ""
    auto_filled_email = ""
    auto_filled_phone = ""
    auto_filled_country_code = "+91"

    error_message = None

    if request.session.get("employee_id"):
        emp_user = EmployeeUser.objects.filter(id=request.session["employee_id"]).first()

        if emp_user:
            auto_filled_name = emp_user.full_name
            auto_filled_email = emp_user.email
            auto_filled_phone = emp_user.phone
            auto_filled_country_code = emp_user.country_code

            employee_data = {
                "full_name": emp_user.full_name,
                "email": emp_user.email,
                "country_code": emp_user.country_code,
                "phone": emp_user.phone
            }

            status_info = EnrollmentRequest.get_user_enrollment_status(emp_user.phone)

            pending_enrollment = status_info.get('pending_enrollment')
            existing_enrollment = status_info.get('enrollment')

            if existing_enrollment and not status_info.get('has_exited'):
                pending_change_request = ChangeRequest.objects.filter(
                    enrollment=existing_enrollment,
                    status="Pending"
                ).first()

            if mode == "change":
                if not existing_enrollment:
                    messages.error(request, "No active enrollment found for change request.")
                    return redirect("enroll")
                if status_info.get('has_exited'):
                    messages.error(request, "You have exited. Cannot request change. Please re-enroll.")
                    return redirect("enroll")

            if mode == "enroll" and status_info.get('has_pending'):
                error_message = status_info.get('error')

    if request.method == "POST":
        raise_type = request.POST.get("raise_type")

        if raise_type and existing_enrollment:
            existing_change = ChangeRequest.objects.filter(
                enrollment=existing_enrollment,
                status="Pending"
            ).first()

            if existing_change:
                messages.error(request, "You already have a pending change request.")
                return redirect(f"/enroll/?mode=change")

            change_request = ChangeRequest.objects.create(
                enrollment=existing_enrollment,
                change_type='bus' if raise_type == 'change_bus' else 'entity',
                status='Pending'
            )

            change_request.previous_entity = existing_enrollment.entity
            change_request.previous_bus = existing_enrollment.bus
            change_request.previous_stop = existing_enrollment.stop

            if raise_type == "change_bus":
                new_bus_id = request.POST.get("bus")
                new_stop_id = request.POST.get("stop")
                if new_bus_id:
                    change_request.new_bus_id = new_bus_id
                if new_stop_id:
                    change_request.new_stop_id = new_stop_id
            elif raise_type == "change_entity":
                new_entity = request.POST.get("entity")
                change_request.new_entity = new_entity

            change_request.save()

            existing_enrollment.is_change_request = True
            existing_enrollment.change_type = raise_type
            existing_enrollment.save(update_fields=['is_change_request', 'change_type'])

            messages.success(request, "Change Request submitted successfully!")
            return redirect("thank_you")

        contact_no = request.POST.get("contact_no")
        if auto_filled_phone:
            contact_no = auto_filled_phone

        status_info = EnrollmentRequest.get_user_enrollment_status(contact_no)

        if not status_info.get('can_enroll'):
            return render(request, "enroll.html", {
                "buses": buses,
                "auto_filled_name": auto_filled_name,
                "auto_filled_email": auto_filled_email,
                "auto_filled_phone": auto_filled_phone,
                "auto_filled_country_code": auto_filled_country_code,
                "existing_enrollment": existing_enrollment,
                "pending_enrollment": pending_enrollment,
                "pending_change_request": pending_change_request,
                "mode": mode,
                "error": status_info.get('error')
            })

        emp_full_name = request.POST.get("name") or auto_filled_name
        emp_email = request.POST.get("email") or auto_filled_email
        country_code = request.POST.get("country_code") or auto_filled_country_code

        role = request.POST.get("role")
        emp_id = request.POST.get("emp_id")
        designation = request.POST.get("designation")
        sub_role = request.POST.get("sub_role")
        working_type = request.POST.get("working_type")
        shift = request.POST.get("shift")

        if not emp_full_name:
            return render(request, "enroll.html", {
                "buses": buses,
                "auto_filled_name": auto_filled_name,
                "auto_filled_email": auto_filled_email,
                "auto_filled_phone": auto_filled_phone,
                "auto_filled_country_code": auto_filled_country_code,
                "mode": mode,
                "error": "Full name is required"
            })

        if not emp_email:
            return render(request, "enroll.html", {
                "buses": buses,
                "auto_filled_name": auto_filled_name,
                "auto_filled_email": auto_filled_email,
                "auto_filled_phone": auto_filled_phone,
                "auto_filled_country_code": auto_filled_country_code,
                "mode": mode,
                "error": "Email is required"
            })

        if role == "Employee" and (not emp_id or not designation):
            return render(request, "enroll.html", {
                "buses": buses,
                "auto_filled_name": auto_filled_name,
                "auto_filled_email": auto_filled_email,
                "auto_filled_phone": auto_filled_phone,
                "auto_filled_country_code": auto_filled_country_code,
                "mode": mode,
                "error": "Employee ID and Designation are required for Employee role."
            })

        if role == "Other" and not sub_role:
            return render(request, "enroll.html", {
                "buses": buses,
                "auto_filled_name": auto_filled_name,
                "auto_filled_email": auto_filled_email,
                "auto_filled_phone": auto_filled_phone,
                "auto_filled_country_code": auto_filled_country_code,
                "mode": mode,
                "error": "Sub Role is required for Other role."
            })

        if not working_type:
            return render(request, "enroll.html", {
                "buses": buses,
                "auto_filled_name": auto_filled_name,
                "auto_filled_email": auto_filled_email,
                "auto_filled_phone": auto_filled_phone,
                "auto_filled_country_code": auto_filled_country_code,
                "mode": mode,
                "error": "Working type is required"
            })

        if working_type != "Shift":
            shift = None

        photo = request.FILES.get("photo")
        if not photo and not existing_enrollment:
            return render(request, "enroll.html", {
                "buses": buses,
                "auto_filled_name": auto_filled_name,
                "auto_filled_email": auto_filled_email,
                "auto_filled_phone": auto_filled_phone,
                "auto_filled_country_code": auto_filled_country_code,
                "mode": mode,
                "error": "Photo is required"
            })

        enrollment = EnrollmentRequest.objects.create(
            name=emp_full_name,
            photo=photo,
            dob=request.POST.get("dob"),
            gender=request.POST.get("gender"),
            email=emp_email,
            country_code=country_code,
            contact_no=contact_no,
            alternate_no=request.POST.get("alternate_no"),
            present_address=request.POST.get("present_address"),
            permanent_address=request.POST.get("permanent_address"),
            entity=request.POST.get("entity"),
            department=request.POST.get("department"),
            role=role,
            sub_role=sub_role if role == "Other" else None,
            emp_id=emp_id if role == "Employee" else None,
            designation=designation if role == "Employee" else None,
            date_of_transport_avail=timezone.now().date(),
            bus_id=request.POST.get("bus"),
            stop_id=request.POST.get("stop"),
            working_type=working_type,
            shift=shift,
            status="Pending",
            user_status="Inactive",
            is_change_request=False,
            change_type=None
        )

        messages.success(request, "Enrollment submitted successfully! Waiting for admin approval.")
        return redirect("thank_you")

    return render(request, "enroll.html", {
        "buses": buses,
        "auto_filled_name": auto_filled_name,
        "auto_filled_email": auto_filled_email,
        "auto_filled_phone": auto_filled_phone,
        "auto_filled_country_code": auto_filled_country_code,
        "existing_enrollment": existing_enrollment,
        "pending_enrollment": pending_enrollment,
        "pending_change_request": pending_change_request,
        "mode": mode,
        "error": error_message
    })


def thank_you(request):
    return render(request, 'enroll_thankyou.html')


def exit_view(request):
    buses = Bus.objects.all()
    stops = Stop.objects.select_related('bus').all()

    if request.method == "POST":
        contact_no = request.POST.get("contact_no")
        date_of_service_ends = request.POST.get("date_of_service_ends")
        stop_id = request.POST.get("stop")
        agree = request.POST.get("agree")
        remarks = request.POST.get("remarks", "")

        errors = {}

        if not contact_no:
            errors["contact_no"] = "Contact number is required"

        if not date_of_service_ends:
            errors["date_of_service_ends"] = "Date of leaving is required"

        if not stop_id:
            errors["stop"] = "Stop is required"

        if not agree:
            errors["agree"] = "You must agree to rules"

        if errors:
            return render(request, "exit.html", {
                "buses": buses,
                "stops": stops,
                "errors": errors,
                "form_data": request.POST
            })

        enrollment = EnrollmentRequest.objects.filter(
            contact_no=contact_no,
            status="Accepted"
        ).order_by("-id").first()

        if not enrollment:
            messages.error(request, "No accepted enrollment found with this contact number.")
            return redirect("exit")

        if enrollment.user_status != "Active":
            messages.error(request, "Your account is inactive. Exit request not allowed.")
            return redirect("exit")

        try:
            existing_exit = ExitRequest.objects.get(enrollment=enrollment)

            if existing_exit.status == "Pending":
                messages.error(request, "Exit request already submitted and pending approval.")
                return redirect("exit")

            if existing_exit.status == "Accepted":
                messages.error(request, "Exit request already approved.")
                return redirect("exit")

            if existing_exit.status == "Rejected":
                existing_exit.date_of_service_ends = date_of_service_ends
                existing_exit.stop_id = stop_id
                existing_exit.bus_no = enrollment.stop.bus.route_number if enrollment.stop and enrollment.stop.bus else ""
                existing_exit.bus_pass_no = enrollment.pass_no
                existing_exit.remarks = remarks
                existing_exit.status = "Pending"
                existing_exit.save()

                messages.success(request, "Exit request resubmitted successfully.")
                return redirect("exit_thank_you")

        except ExitRequest.DoesNotExist:
            pass

        ExitRequest.objects.create(
            enrollment=enrollment,
            employee_name=enrollment.name,
            dob=enrollment.dob,
            gender=enrollment.gender,
            contact_no=enrollment.contact_no,
            present_address=enrollment.present_address,
            permanent_address=enrollment.permanent_address,
            entity=enrollment.entity,
            department=enrollment.department,
            designation=enrollment.designation or "",
            date_of_service_ends=date_of_service_ends,
            stop_id=stop_id,
            bus_no=enrollment.stop.bus.route_number if enrollment.stop and enrollment.stop.bus else "",
            bus_pass_no=enrollment.pass_no,
            remarks=remarks,
        )

        messages.success(request, "Exit request submitted successfully.")
        return redirect("exit_thank_you")

    return render(request, "exit.html", {"buses": buses, "stops": stops})


def buses_view(request):
    buses = Bus.objects.filter(
        is_deleted=False
    ).prefetch_related(
        Prefetch('stops', queryset=Stop.objects.filter(is_deleted=False), to_attr='active_stops')
    ).order_by('route_number')

    return render(request, 'buses.html', {'buses': buses})


def rules(request):
    return render(request, 'rules.html')


def exit_thank_you(request):
    return render(request, 'exit_thankyou.html')


def admin_login(request):
    if request.user.is_authenticated and request.user.is_staff:
        return redirect("home")

    if request.method == "POST":
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')

        if not username or not password:
            messages.error(request, "Please enter both username and password.")
            return render(request, 'register.html', {'show_admin_tab': True})

        user = authenticate(request, username=username, password=password)

        if user is not None and user.is_staff:
            login(request, user)
            request.session['admin_id'] = user.id
            return redirect("home")

        messages.error(request, "Invalid admin username or password.")

    return render(request, 'register.html', {'show_admin_tab': True})


def admin_logout(request):
    logout(request)
    messages.success(request, "Logged out successfully!")
    return redirect("register")


@login_required(login_url='login')
def admin_enrollment(request):
    normal_requests = EnrollmentRequest.objects.filter(
        status="Pending",
        is_change_request=False
    ).order_by('-applied_at')

    change_requests = ChangeRequest.objects.filter(
        status="Pending"
    ).select_related('enrollment', 'previous_bus', 'new_bus', 'previous_stop', 'new_stop').order_by('-requested_at')

    enroll_search = request.GET.get('enroll_search', '')
    if enroll_search:
        normal_requests = normal_requests.filter(
            Q(name__icontains=enroll_search) |
            Q(emp_id__icontains=enroll_search)
        )
        change_requests = change_requests.filter(
            Q(enrollment__name__icontains=enroll_search) |
            Q(enrollment__emp_id__icontains=enroll_search)
        )

    normal_paginator = Paginator(normal_requests, 5)
    normal_page = request.GET.get('page', 1)
    normal_page_obj = normal_paginator.get_page(normal_page)

    if normal_requests:
        normal_page_obj.start_index = normal_paginator.page(normal_page).start_index()
        normal_page_obj.end_index = normal_paginator.page(normal_page).end_index()
    else:
        normal_page_obj.start_index = 0
        normal_page_obj.end_index = 0

    change_paginator = Paginator(change_requests, 5)
    change_page = request.GET.get('change_page', 1)
    change_page_obj = change_paginator.get_page(change_page)

    if change_requests:
        change_page_obj.start_index = change_paginator.page(change_page).start_index()
        change_page_obj.end_index = change_paginator.page(change_page).end_index()
    else:
        change_page_obj.start_index = 0
        change_page_obj.end_index = 0

    all_routes = Bus.objects.filter(is_active=True, is_deleted=False)
    all_stops = Stop.objects.filter(is_deleted=False)

    return render(request, 'enrollment_requests.html', {
        'normal_requests': normal_page_obj,
        'change_requests': change_page_obj,
        'enroll_search': enroll_search,
        'routes': all_routes,
        'stops': all_stops
    })


@login_required(login_url='login')
def exit_requests(request):
    search = request.GET.get("exit_search", "")

    exit_requests = ExitRequest.objects.filter(status="Pending").order_by("-applied_at")

    if search:
        exit_requests = exit_requests.filter(employee_name__icontains=search)

    paginator = Paginator(exit_requests, 1)
    page = request.GET.get("page")

    exit_requests = paginator.get_page(page)

    context = {
        "exit_requests": exit_requests,
        "exit_search": search
    }

    return render(request, "exit_requests.html", context)


@login_required(login_url='login')
def bus_manage(request):
    edit_bus = None
    edit_id = request.GET.get("edit")

    if edit_id:
        edit_bus = get_object_or_404(Bus, id=edit_id)

    if request.method == "POST":
        bus_id = request.POST.get("bus_id")
        route_number = request.POST.get("route_number")
        route_name = request.POST.get("route_name")
        capacity = int(request.POST.get("capacity"))
        is_active = request.POST.get("is_active") == "on"

        if bus_id:
            bus = get_object_or_404(Bus, id=bus_id)
            bus.route_number = route_number
            bus.route_name = route_name
            bus.capacity = capacity
            bus.is_active = is_active
            bus.save()
            messages.success(request, "Bus updated successfully!")
        else:
            bus = Bus.objects.create(
                route_number=route_number,
                route_name=route_name,
                capacity=capacity,
                is_active=is_active,
                is_deleted=False
            )
            messages.success(request, "Bus added successfully!")

        index = 0
        while True:
            stop_name = request.POST.get(f"stop_name_{index}")
            pickup_time = request.POST.get(f"pickup_time_{index}")
            drop_time = request.POST.get(f"drop_time_{index}")

            if not stop_name:
                break

            Stop.objects.create(
                bus=bus,
                stop_name=stop_name,
                pickup_time=pickup_time,
                drop_time=drop_time,
                is_deleted=False
            )
            index += 1

        return redirect("bus_manage")

    buses = Bus.objects.all().prefetch_related('stops')

    for bus in buses:
        print(f"Bus: {bus.route_number}, is_deleted: {bus.is_deleted}")

    return render(request, "addbuses.html", {
        "buses": buses,
        "edit_bus": edit_bus,
        "show_messages": True
    })


def delete_bus(request, bus_id):
    if request.method == "POST":
        bus = get_object_or_404(Bus, id=bus_id)
        bus.is_deleted = True
        bus.save()
        bus.stops.all().update(is_deleted=True)
        messages.success(request, f"Bus {bus.route_number} deleted successfully.")
    return redirect("bus_manage")


def restore_bus(request, bus_id):
    if request.method == "POST":
        bus = get_object_or_404(Bus, id=bus_id)
        bus.is_deleted = False
        bus.deleted_at = None
        bus.save()
        bus.stops.all().update(is_deleted=False, deleted_at=None)
        messages.success(request, f"Bus {bus.route_number} has been restored.")
    return redirect("bus_manage")


def delete_stop(request, stop_id):
    if request.method == "POST":
        stop = get_object_or_404(Stop, id=stop_id)
        stop.is_deleted = True
        stop.deleted_at = timezone.now()
        stop.save()
        messages.success(request, "Stop has been disabled.")
    return redirect('bus_manage')


def restore_stop(request, stop_id):
    if request.method == "POST":
        stop = get_object_or_404(Stop, id=stop_id)
        stop.is_deleted = False
        stop.deleted_at = None
        stop.save()
        messages.success(request, "Stop has been restored.")
    return redirect('bus_manage')


@csrf_exempt
def update_exit_status(request, pk):
    if request.method != "POST":
        return JsonResponse({"error": "Only POST allowed"}, status=405)

    req = get_object_or_404(ExitRequest, pk=pk)
    status = request.POST.get("status", "").strip()

    if status not in ("Accepted", "Rejected"):
        return JsonResponse({"error": "Invalid status"}, status=400)

    if req.status != "Pending":
        return JsonResponse({"error": "This request has already been processed"}, status=400)

    try:
        with transaction.atomic():
            if status == "Accepted":
                enroll = req.enrollment

                if not enroll:
                    return JsonResponse({
                        "success": False,
                        "error": "No enrollment found for this employee."
                    }, status=400)

                enroll.user_status = "Inactive"
                enroll.save()

                req.status = "Accepted"
                req.save()

                ActionLog.objects.create(
                    action=f"Exit ACCEPTED for {req.employee_name} (Pass: {req.bus_pass_no})",
                    performed_by=request.user.username if request.user.is_authenticated else "Admin",
                )

                return JsonResponse({
                    "success": True,
                    "status": "Accepted",
                    "message": f"Exit request accepted. {req.employee_name} has been deactivated."
                })

            elif status == "Rejected":
                req.status = "Rejected"
                req.save()

                ActionLog.objects.create(
                    action=f"Exit REJECTED for {req.employee_name} (Pass: {req.bus_pass_no})",
                    performed_by=request.user.username if request.user.is_authenticated else "Admin",
                )

                return JsonResponse({
                    "success": True,
                    "status": "Rejected",
                    "message": "Exit request rejected successfully."
                })

    except Exception as e:
        return JsonResponse({
            "success": False,
            "error": f"Server error: {str(e)}"
        }, status=500)


def edit_bus(request, bus_id):
    bus = get_object_or_404(Bus, id=bus_id)

    if request.method == 'POST':
        form = BusForm(request.POST, instance=bus)

        if form.is_valid():
            form.save()
            messages.success(request, "Bus updated successfully!")
        else:
            messages.error(request, "Please fill all required fields correctly.")

    return redirect('bus_manage')


def add_stop(request):
    if "admin_id" not in request.session:
        return redirect("admin_login")

    if request.method == "POST":
        bus_id = request.POST.get('bus_id')
        stop_name = request.POST.get('stop_name')
        pickup_time = request.POST.get('pickup_time')
        drop_time = request.POST.get('drop_time')
        stoporder = request.POST.get('stoporder')

        if not bus_id:
            messages.error(request, "Bus ID is required.")
            return redirect('bus_manage')

        if not stop_name:
            messages.error(request, "Stop name is required.")
            return redirect('bus_manage')

        try:
            bus = Bus.objects.get(id=bus_id)

            Stop.objects.create(
                bus=bus,
                stop_name=stop_name,
                pickup_time=pickup_time if pickup_time else None,
                drop_time=drop_time if drop_time else None,
                stoporder=stoporder if stoporder else 0,
                is_deleted=False
            )

            messages.success(request, f"Stop '{stop_name}' added successfully to bus {bus.route_number}.")

        except Bus.DoesNotExist:
            messages.error(request, "Bus not found.")
        except Exception as e:
            messages.error(request, f"Error adding stop: {str(e)}")

    return redirect('bus_manage')


def edit_stop(request, stop_id):
    if "admin_id" not in request.session:
        return redirect("admin_login")

    stop = get_object_or_404(Stop, id=stop_id)

    if request.method == "POST":
        stop.stop_name = request.POST.get('stop_name')
        stop.pickup_time = request.POST.get('pickup_time') or None
        stop.drop_time = request.POST.get('drop_time') or None
        stop.stoporder = request.POST.get('stoporder') or 0
        stop.save()

        messages.success(request, f"Stop '{stop.stop_name}' updated successfully.")
        return redirect('bus_manage')

    return JsonResponse({
        'id': stop.id,
        'stop_name': stop.stop_name,
        'pickup_time': stop.pickup_time.strftime('%H:%M') if stop.pickup_time else '',
        'drop_time': stop.drop_time.strftime('%H:%M') if stop.drop_time else '',
        'stoporder': stop.stoporder,
        'bus_id': stop.bus.id
    })


def dashboard(request):
    buses = Bus.objects.all()
    return render(request, 'admin_dashboard.html', {'buses': buses})


def admin_only(func):
    return func


@admin_only
def download_data_view(request):
    stops = Stop.objects.all().order_by('stop_name')
    return render(request, "download_data.html", {"stops": stops})


@admin_only
def export_enrollment_excel(request, status):
    status = status.capitalize()
    valid = ["Accepted", "Pending", "Rejected"]
    if status not in valid:
        return HttpResponse("Invalid status", status=400)

    from_date = request.GET.get("from")
    to_date = request.GET.get("to")

    qs = EnrollmentRequest.objects.filter(status=status)

    if from_date and to_date:
        qs = qs.filter(applied_at__date__range=[from_date, to_date])

    wb = Workbook()
    ws = wb.active
    ws.title = f"Enrollment_{status}"

    ws.append([
        "ID", "Name", "DOB", "Gender", "Email", "Contact No", "Alternate No",
        "Present Address", "Permanent Address", "Entity", "Department",
        "Role", "Sub Role", "Emp ID", "Designation",
        "Date of Joining",
        "Date of Service Start",
        "Month of Service Start",
        "Route Number", "Stop Name",
        "Working Type", "Shift", "Status", "User Status",
        "Applied At", "Effective Date", "Pass No"
    ])

    for o in qs:
        date_of_joining = str(o.date_of_transport_avail) if o.date_of_transport_avail else ""
        date_of_service_start = date_of_joining
        month_of_service_start = o.date_of_transport_avail.strftime("%B %Y") if o.date_of_transport_avail else ""

        ws.append([
            o.id,
            o.name,
            o.dob.isoformat() if o.dob else "",
            o.gender or "",
            o.email or "",
            o.contact_no or "",
            o.alternate_no or "",
            o.present_address or "",
            o.permanent_address or "",
            o.entity or "",
            o.department or "",
            o.role or "",
            o.sub_role or "",
            o.emp_id or "",
            o.designation or "",
            date_of_joining,
            date_of_service_start,
            month_of_service_start,
            o.stop.bus.route_number if o.stop and o.stop.bus else "",
            o.stop.stop_name if o.stop else "",
            o.working_type or "",
            o.shift or "",
            o.status or "",
            o.user_status or "",
            o.applied_at.strftime("%Y-%m-%d %H:%M:%S") if o.applied_at else "",
            str(o.effective_date) if o.effective_date else "",
            o.pass_no or ""
        ])

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="enrollment_{status}_{from_date}_to_{to_date}.xlsx"'

    wb.save(response)
    return response


@admin_only
def export_exit_excel(request, status):
    status = status.capitalize()
    valid = ["Accepted", "Pending", "Rejected"]
    if status not in valid:
        return HttpResponse("Invalid status", status=400)

    qs = ExitRequest.objects.filter(status=status)

    from_date = request.GET.get("from_date")
    to_date = request.GET.get("to_date")

    if from_date and to_date:
        try:
            from_date = datetime.strptime(from_date, "%Y-%m-%d")
            to_date = datetime.strptime(to_date, "%Y-%m-%d")
            qs = qs.filter(applied_at__date__range=[from_date, to_date])
        except ValueError:
            return HttpResponse("Invalid date format", status=400)

    wb = Workbook()
    ws = wb.active
    ws.title = "Exit Data"

    ws.append([
        "ID", "Employee Name", "DOB", "Gender", "Contact No",
        "Present Address", "Permanent Address",
        "Entity", "Department", "Designation",
        "Date of Leaving",
        "Pickup/Drop ID", "Pickup/Drop Name",
        "Bus No", "Bus Pass No", "Remarks",
        "Status", "Applied At"
    ])

    for o in qs:
        ws.append([
            o.id,
            o.employee_name,
            o.dob.isoformat() if o.dob else "",
            o.gender or "",
            o.contact_no or "",
            o.present_address or "",
            o.permanent_address or "",
            o.entity or "",
            o.department or "",
            o.designation or "",
            o.date_of_service_ends.isoformat() if getattr(o, "date_of_service_ends", None) else "",
            o.stop.id if o.stop else "",
            o.stop.stop_name if o.stop else "",
            o.bus_no or "",
            o.bus_pass_no or "",
            o.remarks or "",
            o.status or "",
            o.applied_at.strftime("%Y-%m-%d %H:%M:%S") if getattr(o, "applied_at", None) else ""
        ])

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    filename = f"exit_{status.lower()}.xlsx"
    response['Content-Disposition'] = f'attachment; filename="{filename}"'

    wb.save(response)
    return response


def load_stops(request):
    bus_id = request.GET.get("bus_id")

    if not bus_id:
        return JsonResponse([], safe=False)

    stops = Stop.objects.filter(bus_id=bus_id).values("id", "stop_name")

    return JsonResponse(list(stops), safe=False)


def enrollment_detail(request, pk):
    enrollment = EnrollmentRequest.objects.get(id=pk)
    buses = Bus.objects.filter(is_active=True)
    return render(request, "enrollment_details.html", {
        "enrollment": enrollment,
        "buses": buses
    })


def transport_dashboard_page(request):
    if not request.user.is_authenticated or not request.user.is_staff:
        return redirect("home")
    return render(request, "transport_dashboard.html")


def dashboard_data(request):
    year = request.GET.get('year')
    month = request.GET.get('month')

    if not year:
        year = datetime.now().year
    else:
        year = int(year)

    monthly_active_data = []

    for m in range(1, 13):
        month_start = datetime(year, m, 1)
        last_day = monthrange(year, m)[1]
        month_end = datetime(year, m, last_day)

        active_count = EnrollmentRequest.objects.filter(
            status='Accepted',
            date_of_transport_avaiable__lte=month_end
        ).filter(
            Q(exit_record__isnull=True) |
            Q(exit_record__date_of_service_ends__gt=month_end)
        ).count()

        monthly_active_data.append({
            "month": m,
            "total": active_count
        })

    pie_data = []

    if month:
        month = int(month)

        month_start = datetime(year, month, 1)
        last_day = monthrange(year, month)[1]
        month_end = datetime(year, month, last_day)

        pie_data = EnrollmentRequest.objects.filter(
            status='Accepted',
            date_of_transport_avaiable__lte=month_end
        ).filter(
            Q(exit_record__isnull=True) |
            Q(exit_record__date_of_service_ends__gt=month_end)
        ).values('role', 'sub_role').annotate(total=Count('id'))

    return JsonResponse({
        "monthly_active_data": monthly_active_data,
        "pie_data": list(pie_data)
    })


def download_active_users(request):
    month = request.GET.get("month")
    year = request.GET.get("year")

    users = EnrollmentRequest.objects.filter(
        status="Accepted",
        user_status="Active"
    )

    if month and year:
        users = users.filter(
            applied_at__month=month,
            applied_at__year=year
        )

    users = users.order_by("-applied_at")

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="active_users.csv"'

    writer = csv.writer(response)

    writer.writerow([
        "Pass No",
        "Name",
        "Employee ID",
        "Email",
        "Contact No",
        "Entity",
        "Department",
        "Designation",
        "Role",
        "Stop",
        "Working Type",
        "User Status",
        "Applied At"
    ])

    for user in users:
        writer.writerow([
            user.pass_no,
            user.name,
            user.emp_id,
            user.email,
            user.contact_no,
            user.entity,
            user.department,
            user.designation,
            user.role,
            user.stop,
            user.working_type,
            user.user_status,
            user.applied_at.strftime("%Y-%m-%d")
        ])

    return response


@login_required(login_url='admin_login')
def admin_management(request):
    """Main admin management page - only for superusers"""

    if not request.user.is_superuser:
        messages.error(request, "Only superadmins can access this page")
        return redirect('admin_dashboard')

    admins = User.objects.filter(is_staff=True).order_by('-date_joined')

    active_admins = admins.filter(is_active=True)
    disabled_admins = admins.filter(is_active=False)

    context = {
        'active_admins': active_admins,
        'disabled_admins': disabled_admins,
        'total_admins': admins.count(),
    }
    return render(request, 'admin_management.html', context)


@login_required(login_url='admin_login')
def create_admin(request):
    """Create new admin user - Returns JSON for AJAX requests"""
    if not request.user.is_superuser:
        return JsonResponse({"success": False, "message": "Only superadmins can create admins"})

    if request.method == "POST":
        username = request.POST.get('username', '').strip()
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '')
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()

        if not username or len(username) < 3:
            return JsonResponse({"success": False, "message": "Username must be at least 3 characters"})

        if not email:
            return JsonResponse({"success": False, "message": "Email is required"})

        if not password or len(password) < 6:
            return JsonResponse({"success": False, "message": "Password must be at least 6 characters"})

        if User.objects.filter(username=username).exists():
            return JsonResponse({
                "success": False,
                "message": f"Username '{username}' already exists"
            })

        if User.objects.filter(email=email).exists():
            return JsonResponse({
                "success": False,
                "message": f"Email '{email}' already exists"
            })

        admin = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name,
            is_staff=True,
            is_active=True
        )

        return JsonResponse({
            "success": True,
            "message": f"Admin '{username}' created successfully!"
        })

    return JsonResponse({"success": False, "message": "Invalid request method"})


@login_required(login_url='admin_login')
def toggle_admin_status(request, admin_id):
    """Enable or disable admin using is_active field"""

    if not request.user.is_superuser:
        messages.error(request, "Only superadmins can change admin status")
        return redirect('admin_dashboard')

    if request.user.id == admin_id:
        messages.error(request, "You cannot disable your own account")
        return redirect('admin_management')

    admin = get_object_or_404(User, id=admin_id, is_staff=True)

    admin.is_active = not admin.is_active
    admin.save()

    status = "enabled" if admin.is_active else "disabled"

    ActionLog.objects.create(
        action=f"Admin {admin.username} {status} by {request.user.username}",
        performed_by=request.user.username
    )

    messages.success(request, f"Admin '{admin.username}' {status} successfully!")
    return redirect('admin_management')


@login_required(login_url='admin_login')
def change_admin_password(request, admin_id):
    """Change admin password - Returns JSON for AJAX requests"""
    if not request.user.is_superuser:
        return JsonResponse({"success": False, "message": "Only superadmins can change passwords"})

    admin = get_object_or_404(User, id=admin_id, is_staff=True)

    if request.method == "POST":
        new_password = request.POST.get('new_password')
        confirm_password = request.POST.get('confirm_password')

        if not new_password or len(new_password) < 6:
            return JsonResponse({
                "success": False,
                "message": "Password must be at least 6 characters"
            })

        if new_password != confirm_password:
            return JsonResponse({
                "success": False,
                "message": "Passwords do not match"
            })

        admin.set_password(new_password)
        admin.save()

        return JsonResponse({
            "success": True,
            "message": f"Password changed successfully for {admin.username}!"
        })

    return JsonResponse({"success": False, "message": "Invalid request method"})


@login_required(login_url='admin_login')
def edit_admin(request, admin_id):
    """Edit admin details - Returns JSON for AJAX requests"""

    if not request.user.is_superuser:
        return JsonResponse({"success": False, "message": "Only superadmins can edit admins"})

    admin = get_object_or_404(User, id=admin_id, is_staff=True)

    if request.method == "GET":
        data = {
            'id': admin.id,
            'username': admin.username,
            'email': admin.email,
            'first_name': admin.first_name,
            'last_name': admin.last_name,
        }
        return JsonResponse(data)

    if request.method == "POST":
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        email = request.POST.get('email', '').strip()

        if not first_name or not last_name:
            return JsonResponse({
                "success": False,
                "message": "First Name and Last Name are required"
            })

        if not email:
            return JsonResponse({
                "success": False,
                "message": "Email is required"
            })

        admin.first_name = first_name
        admin.last_name = last_name
        admin.email = email
        admin.save()

        return JsonResponse({
            "success": True,
            "message": f"Admin '{admin.username}' updated successfully!"
        })

    return JsonResponse({"success": False, "message": "Invalid request method"})


def get_enrollment_by_contact(request):
    contact_no = request.GET.get("contact_no")

    if not contact_no:
        return JsonResponse({"success": False, "error": "Contact number is required"})

    enrollment = EnrollmentRequest.objects.filter(
        contact_no=contact_no,
        status="Accepted"
    ).order_by("-id").first()

    if not enrollment:
        return JsonResponse({"success": False, "error": "No accepted user found with this contact number"})

    if enrollment.user_status != "Active":
        return JsonResponse({"success": False, "error": "User is inactive"})

    try:
        exit_req = ExitRequest.objects.get(enrollment=enrollment)

        if exit_req.status == "Pending":
            return JsonResponse({"success": False, "error": "Exit request already submitted and pending approval"})

        if exit_req.status == "Accepted":
            return JsonResponse({"success": False, "error": "Exit request already approved. You are deactivated."})

    except ExitRequest.DoesNotExist:
        pass

    return JsonResponse({
        "success": True,
        "name": enrollment.name,
        "dob": enrollment.dob.strftime("%Y-%m-%d") if enrollment.dob else "",
        "gender": enrollment.gender,
        "contact_no": enrollment.contact_no,
        "present_address": enrollment.present_address,
        "permanent_address": enrollment.permanent_address,
        "entity": enrollment.entity,
        "department": enrollment.department,
        "designation": enrollment.designation or "",
        "bus_no": enrollment.stop.bus.route_number if enrollment.stop and enrollment.stop.bus else "",
        "stop_id": enrollment.stop.id if enrollment.stop else ""
    })


def download_monthly_users(request):
    year = request.GET.get("year")
    month = request.GET.get("month")

    if not year or not month:
        return HttpResponse("Year and Month required", status=400)

    year = int(year)
    month = int(month)

    month_start = datetime(year, month, 1)
    last_day = monthrange(year, month)[1]
    month_end = datetime(year, month, last_day)

    users = EnrollmentRequest.objects.filter(
        status='Accepted',
        date_of_transport_avail__lte=month_end
    ).filter(
        Q(exit_record__isnull=True) |
        Q(exit_record__date_of_service_ends__gte=month_start)
    ).select_related('stop', 'stop__bus').order_by('-applied_at')

    wb = Workbook()
    ws = wb.active
    ws.title = f"{year}-{month}"

    ws.append([
        "Month",
        "Pass No",
        "Name",
        "Employee ID",
        "Email",
        "Contact",
        "Department",
        "Designation",
        "Role",
        "Sub Role",
        "Bus Number",
        "Stop",
        "Joining Date",
        "Exit Date",
        "Applied Date"
    ])

    for user in users:
        ws.append([
            f"{year}-{month}",
            user.pass_no,
            user.name,
            user.emp_id,
            user.email,
            user.contact_no,
            user.department,
            user.designation,
            user.role,
            user.sub_role,
            user.stop.bus.route_number if user.stop and user.stop.bus else "",
            user.stop.stop_name if user.stop else "",
            user.date_of_transport_avail.strftime("%Y-%m-%d") if user.date_of_transport_avail else "",
            user.exit_record.date_of_service_ends.strftime("%Y-%m-%d") if hasattr(user, 'exit_record') and user.exit_record else "",
            user.applied_at.strftime("%Y-%m-%d") if user.applied_at else ""
        ])

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'monthly_users_{year}_{month}.xlsx'

    wb.save(response)
    return response


def export_all_enrollments_excel(request):
    wb = Workbook()
    ws = wb.active
    ws.title = "All Enrollments"

    ws.append([
        "ID", "Name", "DOB", "Gender", "Email", "Contact No", "Alternate No",
        "Present Address", "Permanent Address", "Entity", "Department",
        "Role", "Sub Role", "Emp ID", "Designation",
        "Date of Joining",
        "Date of Service Start",
        "Month of Service Start",
        "Route Number", "Stop Name",
        "Working Type", "Status", "User Status",
        "Applied At", "Effective Date", "Pass No"
    ])

    enrollments = EnrollmentRequest.objects.select_related("bus", "stop").all().order_by("-applied_at")

    for o in enrollments:
        date_of_joining = str(o.date_of_transport_avail) if o.date_of_transport_avail else ""
        date_of_service_start = date_of_joining
        month_of_service_start = o.date_of_transport_avail.strftime("%B %Y") if o.date_of_transport_avail else ""

        ws.append([
            o.id,
            o.name,
            str(o.dob) if o.dob else "",
            o.gender or "",
            o.email or "",
            o.contact_no or "",
            o.alternate_no or "",
            o.present_address or "",
            o.permanent_address or "",
            o.entity or "",
            o.department or "",
            o.role or "",
            o.sub_role or "",
            o.emp_id or "",
            o.designation or "",
            date_of_joining,
            date_of_service_start,
            month_of_service_start,
            o.bus.route_name if o.bus else "",
            o.stop.stop_name if o.stop else "",
            o.working_type or "",
            o.status or "",
            o.user_status or "",
            o.applied_at.strftime("%Y-%m-%d %H:%M:%S") if o.applied_at else "",
            str(o.effective_date) if o.effective_date else "",
            o.pass_no or ""
        ])

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename="all_enrollments.xlsx"'

    wb.save(response)
    return response


def export_exit_requests_excel(request):
    wb = Workbook()
    ws = wb.active
    ws.title = "Exit Requests"

    ws.append([
        "ID", "Employee Name", "Contact No", "Entity", "Department",
        "Designation", "Bus No", "Bus Pass No", "Stop",
        "Date of Leaving", "Status", "Applied At"
    ])

    exit_requests = ExitRequest.objects.select_related("stop").all().order_by("-applied_at")

    for r in exit_requests:
        ws.append([
            r.id,
            r.employee_name,
            r.contact_no,
            r.entity,
            r.department,
            r.designation,
            r.bus_no,
            r.bus_pass_no,
            r.stop.stop_name if r.stop else "",
            str(r.date_of_service_ends),
            r.status,
            r.applied_at.strftime("%Y-%m-%d %H:%M:%S") if r.applied_at else ""
        ])

    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = 'attachment; filename="exit_requests.xlsx"'

    wb.save(response)
    return response



def home(request):
    # -----------------------------
    # Admin access
    # -----------------------------
    if request.user.is_authenticated and request.user.is_staff:
        return render(request, "home.html")

    # -----------------------------
    # Employee access
    # -----------------------------
    if "employee_id" in request.session:
        emp_user_id = request.session["employee_id"]
        emp_phone = request.session.get("emp_phone")
        emp_name = request.session.get("emp_name", "Employee")

        enrollment = None
        pending_enrollment = None
        pending_change_request = None

        if emp_phone:
            # Get all enrollments for this user
            all_enrollments = EnrollmentRequest.objects.filter(
                contact_no=emp_phone
            ).order_by("-id")
            
            # Check for PENDING enrollment first
            pending_enrollment = all_enrollments.filter(status="Pending").first()
            
            # If no pending, get ACCEPTED enrollment
            if not pending_enrollment:
                enrollment = all_enrollments.filter(status="Accepted").first()
            
            # If enrollment exists, check exit status
            if enrollment:
                # Check if exit is approved
                exit_approved = ExitRequest.objects.filter(
                    enrollment=enrollment,
                    status="Accepted"
                ).exists()
                
                if exit_approved:
                    # User has exited - treat as no active enrollment
                    enrollment = None
                else:
                    # Check for pending change request
                    pending_change_request = ChangeRequest.objects.filter(
                        enrollment=enrollment,
                        status="Pending"
                    ).first()

        return render(request, "home.html", {
            "enrollment": enrollment,
            "pending_enrollment": pending_enrollment,
            "pending_change_request": pending_change_request,
            "employee_name": emp_name
        })

@csrf_exempt
def update_enrollment_status(request, id):
    """
    Unified endpoint to handle both enrollment and change request updates
    """
    if request.method != "POST":
        return JsonResponse({"success": False, "message": "Invalid request method."})

    # Check if this is a change request or enrollment
    try:
        change_request = ChangeRequest.objects.get(id=id)
        is_change_request = True
    except ChangeRequest.DoesNotExist:
        change_request = None
        is_change_request = False
    
    # ==================================================
    # 🔄 HANDLE CHANGE REQUEST
    # ==================================================
    if is_change_request:
        status = request.POST.get("status")
        
        if not status:
            return JsonResponse({"success": False, "message": "Status is required."})
        
        if status == "Rejected":
            rejection_reason = request.POST.get("rejection_reason", "")
            
            change_request.status = "Rejected"
            change_request.rejection_reason = rejection_reason
            change_request.processed_at = timezone.now()
            change_request.processed_by = request.user.username if request.user.is_authenticated else "Admin"
            change_request.save()
            
            # Reset enrollment change flags
            enrollment = change_request.enrollment
            enrollment.is_change_request = False
            enrollment.change_type = None
            enrollment.save(update_fields=['is_change_request', 'change_type'])
            
            return JsonResponse({
                "success": True,
                "message": "Change request rejected successfully."
            })
        
        elif status == "Accepted":
            # Apply the changes to enrollment
            enrollment = change_request.enrollment
            
            if change_request.change_type == 'entity':
                enrollment.entity = change_request.new_entity
            
            elif change_request.change_type == 'bus':
                if change_request.new_bus:
                    enrollment.bus = change_request.new_bus
                if change_request.new_stop:
                    enrollment.stop = change_request.new_stop
            
            # Reset change flags
            enrollment.is_change_request = False
            enrollment.change_type = None
            enrollment.save()
            
            # Update change request status
            change_request.status = "Accepted"
            change_request.processed_at = timezone.now()
            change_request.processed_by = request.user.username if request.user.is_authenticated else "Admin"
            change_request.save()
            
            # Send notification email about the change
            try:
                send_change_approved_email(enrollment, change_request)
            except Exception as e:
                print(f"Email error: {e}")
            
            return JsonResponse({
                "success": True,
                "message": f"Change request accepted and applied successfully."
            })
        
        else:
            return JsonResponse({"success": False, "message": "Invalid status value."})
    
    # ==================================================
    # 🔄 HANDLE REGULAR ENROLLMENT
    # ==================================================
    else:
        try:
            req = EnrollmentRequest.objects.select_related("stop__bus", "bus").get(id=id)
        except EnrollmentRequest.DoesNotExist:
            return JsonResponse({"success": False, "message": "Enrollment not found."})

        status = request.POST.get("status")

        if not status:
            return JsonResponse({"success": False, "message": "Status is required."})

        # ==================================================
        # 🔴 REJECT FLOW
        # ==================================================
        if status == "Rejected":

            email_sent, error_detail = send_reject_email_with_error(req)

            if not email_sent:
                return JsonResponse({
                    "success": False,
                    "message": f"Reject failed: {error_detail}"
                })

            req.status = "Rejected"
            req.user_status = "Inactive"
            req.effective_date = None

            req.save(update_fields=["status", "user_status", "effective_date"])

            save_or_update_enrollment_to_excel(req)

            return JsonResponse({
                "success": True,
                "message": "Rejected and email sent successfully."
            })

        # ==================================================
        # 🟢 ACCEPT FLOW
        # ==================================================
        elif status == "Accepted":

            bus_id = request.POST.get("bus_id")
            stop_id = request.POST.get("stop_id")
            effective_date = request.POST.get("effective_date")

            if not bus_id:
                return JsonResponse({"success": False, "message": "Route is required."})

            # Fetch bus
            try:
                bus = Bus.objects.get(id=bus_id, is_active=True)
            except Bus.DoesNotExist:
                return JsonResponse({"success": False, "message": "Invalid route selected."})

            # Fetch stop if provided
            stop_obj = None
            if stop_id:
                try:
                    stop_obj = Stop.objects.get(id=stop_id, bus=bus)
                except Stop.DoesNotExist:
                    return JsonResponse({"success": False, "message": "Invalid stop selected."})

            # Auto pick first stop
            if not stop_obj:
                stop_obj = Stop.objects.filter(bus=bus).first()

            if not stop_obj:
                return JsonResponse({"success": False, "message": "No stops found for selected route."})

            # Check seats
            if bus.remaining_seats <= 0:
                return JsonResponse({"success": False, "message": "Selected bus is full."})

            # Effective date conversion
            if effective_date:
                try:
                    effective_date = datetime.strptime(effective_date, "%Y-%m-%d").date()
                except ValueError:
                    return JsonResponse({"success": False, "message": "Invalid effective date format."})
            else:
                effective_date = timezone.now().date()

            # Assign values
            req.bus = bus
            req.stop = stop_obj
            req.status = "Accepted"
            req.user_status = "Active"
            req.effective_date = effective_date

            # ✅ IMPORTANT FIX:
            # If pass_no already exists, update only fields
            if req.pass_no:
                req.save(update_fields=["bus", "stop", "status", "user_status", "effective_date"])
            else:
                req.save()
                
            print("\n" + "🔵"*30)
            print(f"DEBUG: About to call save_or_update_enrollment_to_excel")
            print(f"DEBUG: Enrollment ID: {req.id}")
            print(f"DEBUG: Enrollment Name: {req.name}")
            print(f"DEBUG: MEDIA_ROOT from settings: {settings.MEDIA_ROOT}")
            print("🔵"*30 + "\n")

# Call the function
            result = save_or_update_enrollment_to_excel(req)

            print("\n" + "🟢"*30)
            print(f"DEBUG: Excel function returned: {result}")
            print("🟢"*30 + "\n")# first time accept -> allow signal to generate pass_no

            save_or_update_enrollment_to_excel(req)

            email_sent, error_detail = send_accept_info_email_with_error(req)

            if not email_sent:
                return JsonResponse({
                    "success": False,
                    "message": f"Accepted but email failed: {error_detail}"
                })

            return JsonResponse({
                "success": True,
                "message": "Enrollment accepted and info email sent successfully."
            })

        # ==================================================
        # 🟡 PENDING FLOW
        # ==================================================
        elif status == "Pending":

            req.status = "Pending"
            req.user_status = "Inactive"
            req.effective_date = None
            req.pass_no = None

            req.save(update_fields=["status", "user_status", "effective_date", "pass_no"])

            save_or_update_enrollment_to_excel(req)

            return JsonResponse({
                "success": True,
                "message": "Enrollment set to Pending."
            })

        return JsonResponse({
            "success": False,
            "message": "Invalid status value."
        })
    

  
def merge_bus_page(request):

    buses = Bus.objects.filter(is_active=True)

    merge_logs = BusMergeLog.objects.filter(_is_deleted=False).select_related(
        "source_bus", "target_bus"
    ).order_by("-merged_at")

    return render(request, "merge_bus.html", {
        "buses": buses,
        "merge_logs": merge_logs
    })
def employee_register(request):
    if request.method == "POST":
        full_name = request.POST.get("full_name")
        email = request.POST.get("email")
        country_code = request.POST.get("country_code")
        phone = request.POST.get("phone")
        password = request.POST.get("password")

        # Validation
        if not full_name or not email or not phone or not password:
            messages.error(request, "All fields are required!")
            return render(request, "register.html")

        # check duplicates
        if EmployeeUser.objects.filter(phone=phone).exists():
            messages.error(request, "Phone number already registered! You can try with another phone number")
            return redirect('register')

        if EmployeeUser.objects.filter(email=email).exists():
            messages.error(request, "Email already registered!")
            return render(request, "register.html")

        # hash password
        hashed_password = make_password(password)

        # save data
        emp = EmployeeUser.objects.create(
            full_name=full_name,
            email=email,
            country_code=country_code,
            phone=phone,
            password=hashed_password
        )

        # Auto-login after registration
        request.session.flush()
        request.session["employee_id"] = emp.id  # This is what enroll view checks
        request.session["emp_name"] = emp.full_name
        request.session["emp_phone"] = emp.phone
        request.session["emp_email"] = emp.email

        messages.success(request, f"Registration successful! Welcome {full_name}!")
        return redirect("home")

    return render(request, "register.html")

def employee_login(request):
    if request.method == "POST":
        country_code = request.POST.get("country_code")
        phone = request.POST.get("phone")
        password = request.POST.get("password")

        try:
            emp = EmployeeUser.objects.get(country_code=country_code, phone=phone)
        except EmployeeUser.DoesNotExist:
            messages.error(request, "Invalid phone number!")
            return redirect("register")

        if not check_password(password, emp.password):
            messages.error(request, "Invalid password!")
            return redirect("register")

        request.session.flush()

        request.session["employee_id"] = emp.id
        request.session["emp_name"] = emp.full_name
        request.session["emp_phone"] = emp.phone
        request.session["emp_email"] = emp.email

        messages.success(request, f"Welcome back, {emp.full_name}!")
        return redirect("home")

    return render(request, "register.html")


def employee_logout(request):
    request.session.pop("employee_id", None)
    request.session.pop("employee_name", None)
    messages.success(request, "Logged out successfully!")
    return redirect("register")


def get_bus_employees(request):

    bus_id = request.GET.get("bus_id")

    if not bus_id:
        return JsonResponse({"employees": []})

    employees = EnrollmentRequest.objects.filter(
        stop__bus_id=bus_id,
        status="Accepted",
        user_status="Active"
    ).select_related("stop", "stop__bus")

    data = []
    for emp in employees:
        data.append({
            "id": emp.id,
            "employee_id": emp.emp_id,
            "name": emp.name,
            "route_name": emp.stop.bus.route_name if emp.stop and emp.stop.bus else "",
            "stop_name": emp.stop.stop_name if emp.stop else "",
        })

    return JsonResponse({"employees": data})


@require_POST
@transaction.atomic
def merge_selected_employees(request):

    source_bus_id = request.POST.get("source_bus")
    target_bus_id = request.POST.get("target_bus")
    target_stop_id = request.POST.get("target_stop")
    effective_date = request.POST.get("effective_date")
    employees_ids = request.POST.get("employees")  # comma separated IDs

    # ---------------- VALIDATIONS ----------------
    if not source_bus_id:
        return JsonResponse({"success": False, "error": "Source bus is required."})

    if not target_bus_id:
        return JsonResponse({"success": False, "error": "Target bus is required."})

    if source_bus_id == target_bus_id:
        return JsonResponse({"success": False, "error": "Source bus and target bus cannot be same."})

    if not target_stop_id:
        return JsonResponse({"success": False, "error": "Target stop is required."})

    if not effective_date:
        return JsonResponse({"success": False, "error": "Effective date is required."})

    if not employees_ids:
        return JsonResponse({"success": False, "error": "Please select at least one employee."})

    # Date conversion
    try:
        effective_date = datetime.strptime(effective_date, "%Y-%m-%d").date()
    except ValueError:
        return JsonResponse({"success": False, "error": "Invalid date format."})

    if effective_date < date.today():
        return JsonResponse({"success": False, "error": "Effective date cannot be in the past."})

    # Fetch buses
    source_bus = get_object_or_404(Bus, id=source_bus_id)
    target_bus = get_object_or_404(Bus, id=target_bus_id)

    if not source_bus.is_active:
        return JsonResponse({"success": False, "error": "Source bus is not active."})

    if not target_bus.is_active:
        return JsonResponse({"success": False, "error": "Target bus is not active."})

    # Target stop validation (must belong to target bus)
    try:
        target_stop = Stop.objects.get(id=target_stop_id, bus=target_bus)
    except Stop.DoesNotExist:
        return JsonResponse({"success": False, "error": "Selected stop does not belong to target bus."})

    # Employee list conversion
    emp_ids_list = [x.strip() for x in employees_ids.split(",") if x.strip()]

    if len(emp_ids_list) == 0:
        return JsonResponse({"success": False, "error": "No employees selected."})

    # Fetch employees only from source bus
    employees = EnrollmentRequest.objects.filter(
        id__in=emp_ids_list,
        stop__bus=source_bus,
        status="Accepted",
        user_status="Active"
    ).select_related("stop")

    affected_count = employees.count()

    if affected_count == 0:
        return JsonResponse({"success": False, "error": "No valid employees found under selected source bus."})

    # Capacity check
    current_target_count = EnrollmentRequest.objects.filter(
        stop__bus=target_bus,
        status="Accepted",
        user_status="Active"
    ).count()

    if current_target_count + affected_count > target_bus.capacity:
        return JsonResponse({
            "success": False,
            "error": f"Target bus capacity is not sufficient. Available seats: {target_bus.capacity - current_target_count}"
        })

    # ---------------- MERGE PROCESS ----------------
    for emp in employees:
        emp.stop = target_stop
        emp.save(update_fields=["stop"])   # ✅ safe (no duplicate pass_no)

        # send email
        send_merge_email(emp, source_bus, target_bus, effective_date)

    # Save merge log
    BusMergeLog.objects.create(
        source_bus=source_bus,
        target_bus=target_bus,
        affected_employees=affected_count,
        merged_by=request.user.username if request.user.is_authenticated else "Admin",
        effective_date=effective_date
    )

    # Save action log
    ActionLog.objects.create(
        action=f"Merged {affected_count} employees from {source_bus.route_name} to {target_bus.route_name} (Stop: {target_stop.stop_name}, Effective: {effective_date})",
        performed_by=request.user.username if request.user.is_authenticated else "Admin"
    )

    return JsonResponse({
        "success": True,
        "message": f"{affected_count} employees merged successfully to {target_bus.route_name} ({target_stop.stop_name})."
    })
    

def get_bus_stops(request):
    bus_id = request.GET.get("bus_id")

    stops = Stop.objects.filter(bus_id=bus_id)

    data = []
    for s in stops:
        data.append({
            "id": s.id,
            "stop_name": s.stop_name
        })

    return JsonResponse({"stops": data})

from openpyxl import Workbook
from django.http import HttpResponse
from .models import ChangeRequest

def export_change_requests_excel(request):
    wb = Workbook()
    ws = wb.active
    ws.title = "Change Requests"

    ws.append([
        "ID", "Employee Name", "Change Type",
        "Previous Entity", "New Entity",
        "Previous Bus", "New Bus",
        "Previous Stop", "New Stop",
        "Status", "Requested At"
    ])

    change_requests = ChangeRequest.objects.select_related(
        "enrollment", "previous_bus", "new_bus", "previous_stop", "new_stop"
    ).all().order_by("-id")

    for cr in change_requests:
        ws.append([
            cr.id,
            cr.enrollment.name if cr.enrollment else "",
            cr.change_type,
            cr.previous_entity if cr.change_type == "entity" else "",
            cr.new_entity if cr.change_type == "entity" else "",
            cr.previous_bus.route_name if cr.previous_bus else "",
            cr.new_bus.route_name if cr.new_bus else "",
            cr.previous_stop.stop_name if cr.previous_stop else "",
            cr.new_stop.stop_name if cr.new_stop else "",
            cr.status,
            cr.requested_at.strftime("%d-%m-%Y %H:%M") if cr.requested_at else ""
        ])

    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = 'attachment; filename="change_requests.xlsx"'

    wb.save(response)
    return response

# ================= FORGOT PASSWORD =================
def forgot_password(request):
    if request.method == "POST":
        email = request.POST.get("email")

        try:
            user = EmployeeUser.objects.get(email=email)
        except EmployeeUser.DoesNotExist:
            messages.error(request, "Email not registered.")
            return redirect("forgot_password")

        otp = str(random.randint(100000, 999999))

        PasswordResetOTP.objects.create(user=user, otp=otp)

        send_mail(
            subject="Password Reset OTP",
            message=f"Your OTP for password reset is: {otp}. It is valid for 10 minutes.",
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
            fail_silently=False,
        )

        request.session["reset_email"] = email
        messages.success(request, "OTP sent to your email.")
        return redirect("verify_otp")

    return render(request, "forgot_password.html")


# ================= VERIFY OTP =================
def verify_otp(request):
    email = request.session.get("reset_email")

    if not email:
        messages.error(request, "Session expired. Try again.")
        return redirect("forgot_password")

    if request.method == "POST":
        entered_otp = request.POST.get("otp")

        try:
            user = EmployeeUser.objects.get(email=email)
            otp_obj = PasswordResetOTP.objects.filter(user=user, otp=entered_otp, is_used=False).last()
        except:
            otp_obj = None

        if not otp_obj:
            messages.error(request, "Invalid OTP.")
            return redirect("verify_otp")

        if otp_obj.is_expired():
            messages.error(request, "OTP expired. Please request again.")
            return redirect("forgot_password")

        otp_obj.is_used = True
        otp_obj.save()

        request.session["otp_verified"] = True
        messages.success(request, "OTP verified successfully.")
        return redirect("reset_password")

    return render(request, "verify_otp.html")


# ================= RESET PASSWORD =================
def reset_password(request):
    email = request.session.get("reset_email")
    otp_verified = request.session.get("otp_verified")

    if not email or not otp_verified:
        messages.error(request, "Unauthorized access.")
        return redirect("forgot_password")

    if request.method == "POST":
        password = request.POST.get("password")
        confirm_password = request.POST.get("confirm_password")

        if password != confirm_password:
            messages.error(request, "Passwords do not match.")
            return redirect("reset_password")

        user = EmployeeUser.objects.get(email=email)

        # Store hashed password (IMPORTANT)
        user.password = make_password(password)
        user.save()

        # clear session
        request.session.flush()

        messages.success(request, "Password reset successfully. Please login.")
        return redirect("employee_login")

    return render(request, "reset_password.html")