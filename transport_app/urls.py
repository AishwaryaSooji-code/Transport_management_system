from django.urls import path
from . import views
from django.contrib.auth import views as auth_views

urlpatterns = [

    # Public views
    path('home/', views.home, name='home'),
    path('enroll/', views.enroll, name='enroll'),
    path('exit/', views.exit_view, name='exit'),
    path('thank-you/', views.thank_you, name='thank_you'),
    path('exit-thank-you/', views.exit_thank_you, name='exit_thank_you'),
    path('rules/', views.rules, name='rules'),
    path('buses/', views.buses_view, name='buses'),
    path('buspass_template/', views.buspass_template, name='buspass_template'),

    # Auth
    path('admin-login/', views.admin_login, name='admin_login'),
    path('admin-logout/', views.admin_logout, name='admin_logout'),

    # Dashboard
    path('admin-dashboard/', views.admin_enrollment, name='admin-dashboard'),
    path('dashboard/', views.dashboard, name='dashboard'),
    
    # AJAX
    path("ajax/load-stops/", views.load_stops, name="load_stops"),

    # Enrollment
    path("admin/enrollment/<int:pk>/", views.enrollment_detail, name="enrollment_detail"),
    path('enrollment/update/<int:id>/', views.update_enrollment_status, name='update_enrollment_status'),

    # Exit
    path('exit-requests/', views.exit_requests, name='exit_requests'),
    path('exit/update/<int:pk>/', views.update_exit_status, name='update_exit_status'),
 
    # Bus Management
    path('bus/edit/<int:bus_id>/', views.edit_bus, name='edit_bus'),
    path('addbuses/', views.bus_manage, name='bus_manage'),

    # Stops
    path('stop/add/', views.add_stop, name='add_stop'),
    path('stop/edit/<int:stop_id>/', views.edit_stop, name='edit_stop'),
    path('bus/delete/<int:bus_id>/', views.delete_bus, name='delete_bus'),
    path('bus/restore/<int:bus_id>/', views.restore_bus, name='restore_bus'),
    path('stop/delete/<int:stop_id>/', views.delete_stop, name='delete_stop'),
    path('stop/restore/<int:stop_id>/', views.restore_stop, name='restore_stop'),
 
    # Downloads - FIXED
    path('download-data/', views.download_data_view, name='download_data'),
    path('export/enrollment/<str:status>/', views.export_enrollment_excel, name='export_enrollment_excel'),  # ✅ Uses the correct function
    path('export/exit/<str:status>/', views.export_exit_excel, name='export_exit_excel'),
    path('export/all-enrollments/', views.export_all_enrollments_excel, name='export_all_enrollments'),
    path('export/exit-requests/', views.export_exit_requests_excel, name='export_exit_requests_excel'),
    # Merge Bus
    path("merge_bus/", views.merge_bus_page, name="merge_bus_page"),
    
    # Dashboard & Reports
    path("transport-dashboard/", views.transport_dashboard_page, name='transport_dashboard_page'),
    path('dashboard-data/', views.dashboard_data, name='dashboard_data'),
    path('download-active-users/', views.download_active_users, name='download_active_users'),
    path('download-monthly-users/', views.download_monthly_users, name='download_monthly_users'),

    # Admin Management
    path('admin-management/', views.admin_management, name='admin_management'),
    path('admin-management/create/', views.create_admin, name='create_admin'),
    path('admin-management/toggle/<int:admin_id>/', views.toggle_admin_status, name='toggle_admin_status'),
    path('admin-management/change-password/<int:admin_id>/', views.change_admin_password, name='change_admin_password'),
    path('admin-management/edit/<int:admin_id>/', views.edit_admin, name='edit_admin'),
    
    # Registration & Login
    path('', views.register, name='register'),
    path("employee-register/", views.employee_register, name="employee_register"),
    path("employee-login/", views.employee_login, name="employee_login"),
    path('logout/', views.employee_logout, name='employee_logout'),

    # AJAX endpoints
    path("ajax/get-enrollment-contact/", views.get_enrollment_by_contact, name="get_enrollment_by_contact"),
    path("get_bus_employees/", views.get_bus_employees, name="get_bus_employees"),
    path("merge_selected_employees/", views.merge_selected_employees, name="merge_selected_employees"),
    path("get_bus_stops/", views.get_bus_stops, name="get_bus_stops"),
    
    # Exports - FIXED: Remove duplicates
    path("forgot-password/", views.forgot_password, name="forgot_password"),
    path("verify-otp/", views.verify_otp, name="verify_otp"),
    path("reset-password/", views.reset_password, name="reset_password"),
    path("export-change-requests/", views.export_change_requests_excel, name="export_change_requests_excel"),

]   