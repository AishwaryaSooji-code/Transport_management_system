import os
from calendar import monthrange
from datetime import date
from openpyxl import Workbook, load_workbook
from django.conf import settings
from django.http import HttpResponse
from .models import EnrollmentRequest, ExitRequest


# ================================
# GET MONTHLY ACTIVE USERS
# ================================
def get_monthly_active_users(year, month):
    start_date = date(year, month, 1)
    last_day = monthrange(year, month)[1]
    end_date = date(year, month, last_day)

    enrollments = EnrollmentRequest.objects.filter(
        status="Accepted",
        date_of_joining__lte=end_date,
        user_status="Active"
    )

    exited_passes = ExitRequest.objects.filter(
        status="Accepted",
        date_of_leaving__lt=start_date
    ).values_list("bus_pass_no", flat=True)

    enrollments = enrollments.exclude(pass_no__in=exited_passes)
    return enrollments


# ================================
# DOWNLOAD MONTHLY TRANSPORT DATA AS EXCEL
# ================================
def download_monthly_transport_data(request):
    year = int(request.GET.get("year"))
    month = int(request.GET.get("month"))

    users = get_monthly_active_users(year, month)

    wb = Workbook()
    ws = wb.active
    ws.title = "Monthly Transport Usage"

    ws.append(["Month", "Year", "Total Users"])
    ws.append([month, year, users.count()])

    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = "attachment; filename=monthly_transport_usage.xlsx"
    wb.save(response)
    return response

# utils.py
# utils.py
import os
from openpyxl import Workbook, load_workbook
from django.conf import settings
from datetime import datetime

def save_or_update_enrollment_to_excel(obj):
    """
    Save or update enrollment data to Excel file in media/excel folder
    """
    try:
        print("\n" + "="*60)
        print("📊 SAVING ENROLLMENT TO EXCEL")
        print(f"📊 Enrollment ID: {obj.id}")
        print(f"📊 Enrollment Name: {obj.name}")
        
        # ✅ Use Django's MEDIA_ROOT setting (THIS IS THE FIX)
        media_root = settings.MEDIA_ROOT
        print(f"📁 MEDIA_ROOT: {media_root}")
        
        # Create excel folder path inside media
        folder_path = os.path.join(media_root, "excel")
        print(f"📁 Excel folder path: {folder_path}")
        
        # Create folder if it doesn't exist
        os.makedirs(folder_path, exist_ok=True)
        print(f"✅ Folder created/verified")
        
        # Full file path
        file_path = os.path.join(folder_path, "enrollment_data.xlsx")
        print(f"📄 File will be saved at: {file_path}")
        
        # Define headers with all required columns
        headers = [
            "ID", "Name", "Photo", "DOB", "Gender", "Email",
            "Country Code", "Contact No", "Alternate No",
            "Present Address", "Permanent Address",
            "Entity", "Department",
            "Role", "Sub Role",
            "Emp ID", "Designation",
            "Date of Joining",
            "Date of Service Start",
            "Month of Service Start",
            "Working Type", "Shift",
            "Bus Route", "Stop",
            "Status", "User Status",
            "Applied At", "Effective Date", "Pass No"
        ]
        
        # Create new file or load existing
        if not os.path.exists(file_path):
            print("📝 Creating new Excel file...")
            wb = Workbook()
            ws = wb.active
            ws.title = "Enrollment Data"
            ws.append(headers)
            wb.save(file_path)
            print(f"✅ New file created at: {file_path}")
            print(f"✅ File size: {os.path.getsize(file_path)} bytes")
        else:
            print("📂 Loading existing Excel file...")
            wb = load_workbook(file_path)
            ws = wb.active
            print(f"✅ File loaded, current rows: {ws.max_row}")
        
        # Prepare date values
        date_of_joining = str(obj.date_of_transport_avail) if obj.date_of_transport_avail else ""
        date_of_service_start = date_of_joining
        month_of_service_start = obj.date_of_transport_avail.strftime("%B %Y") if obj.date_of_transport_avail else ""
        
        print(f"📅 Date of Joining: {date_of_joining}")
        print(f"📅 Month of Service Start: {month_of_service_start}")
        
        # Prepare complete row data
        row_data = [
            obj.id,
            obj.name,
            obj.photo.url if obj.photo else "",
            str(obj.dob) if obj.dob else "",
            obj.gender,
            obj.email,
            obj.country_code,
            obj.contact_no,
            obj.alternate_no if obj.alternate_no else "",
            obj.present_address,
            obj.permanent_address,
            obj.entity,
            obj.department,
            obj.role,
            obj.sub_role if obj.sub_role else "",
            obj.emp_id if obj.emp_id else "",
            obj.designation if obj.designation else "",
            date_of_joining,
            date_of_service_start,
            month_of_service_start,
            obj.working_type,
            obj.shift if obj.shift else "",
            obj.bus.route_name if obj.bus else "",
            obj.stop.stop_name if obj.stop else "",
            obj.status,
            obj.user_status,
            str(obj.applied_at) if obj.applied_at else "",
            str(obj.effective_date) if obj.effective_date else "",
            obj.pass_no if obj.pass_no else ""
        ]
        
        print(f"📊 Row data prepared, {len(row_data)} columns")
        
        # Update or append
        row_found = False
        for row in range(2, ws.max_row + 1):
            excel_id = str(ws.cell(row=row, column=1).value).strip() if ws.cell(row=row, column=1).value else ""
            if excel_id == str(obj.id).strip():
                row_found = True
                for col_idx, value in enumerate(row_data, start=1):
                    ws.cell(row=row, column=col_idx, value=value)
                print(f"✅ Updated existing row {row} for ID: {obj.id}")
                break
        
        if not row_found:
            ws.append(row_data)
            print(f"✅ Appended new row for ID: {obj.id}")
        
        # Save the workbook
        wb.save(file_path)
        print(f"✅ Excel file saved successfully!")
        print(f"✅ File location: {file_path}")
        print(f"✅ File size: {os.path.getsize(file_path)} bytes")
        print("="*60)
        
        return True
        
    except Exception as e:
        print(f"❌ ERROR in save_or_update_enrollment_to_excel: {str(e)}")
        import traceback
        traceback.print_exc()
        return False