from django.db import models
from django.utils import timezone
from django.contrib.auth.hashers import make_password, check_password

from django.db import models
from django.utils import timezone
from django.contrib.auth.hashers import make_password, check_password

from django.db import models

class EmployeeUser(models.Model):
    full_name = models.CharField(max_length=100)
    email = models.EmailField(unique=True)

    country_code = models.CharField(max_length=10, default="+91")
    phone = models.CharField(max_length=10, unique=True)

    password = models.CharField(max_length=255)

    register_date = models.DateTimeField(auto_now_add=True)   # auto store register date/time

    def __str__(self):
        return f"{self.full_name} - {self.phone}"




 

# In your models.py

class Bus(models.Model):
    route_number = models.CharField(max_length=20, null=True, blank=True)
    route_name = models.CharField(max_length=100)
    capacity = models.IntegerField()
    is_active = models.BooleanField(default=True)
    is_deleted = models.BooleanField(default=False)  # New field for soft delete
    deleted_at = models.DateTimeField(null=True, blank=True)  # Optional: track when deleted

    def __str__(self):
        return f"{self.route_name} - {self.route_number}"
    
    @property
    def remaining_seats(self):
        from .models import EnrollmentRequest
        accepted = EnrollmentRequest.objects.filter(
            stop__bus=self,
            status="Accepted"
        ).count()
        return self.capacity - accepted


class Stop(models.Model):
    bus = models.ForeignKey(
        Bus,
        on_delete=models.CASCADE,
        related_name="stops",
    )
    stop_name = models.CharField(max_length=100)
    pickup_time = models.TimeField(null=True)
    drop_time = models.TimeField(null=True)
    stoporder = models.PositiveIntegerField(null=True)
    is_deleted = models.BooleanField(default=False)  # New field for soft delete
    deleted_at = models.DateTimeField(null=True, blank=True)  # Optional
    
    class Meta:
        ordering = ['stoporder']

    def __str__(self):
        return self.stop_name


# --------------------------
# 3️ Enrollment Request Model
# --------------------------
from django.db import models
from django.utils import timezone


class EnrollmentRequest(models.Model):

    ROLE_CHOICES = [
        ('Employee', 'Employee'),
        ('Other', 'Other'),
        ('New Joinee', 'New Joinee')
    ]

    STATUS_CHOICES = [
        ('Pending', 'Pending'),
        ('Accepted', 'Accepted'),
        ('Rejected', 'Rejected')
    ]

    USER_STATUS_CHOICES = [
        ('Active', 'Active'),
        ('Inactive', 'Inactive')
    ]

    WORKING_TYPE_CHOICES = [
        ('General', 'General'),
        ('Shift', 'Shift')
    ]

    SHIFT_CHOICES = [
        ('1', 'Shift 1'),
        ('2', 'Shift 2'),
        ('3', 'Shift 3')
    ]

    name = models.CharField(max_length=100)
    photo = models.ImageField(upload_to='photos/')
    dob = models.DateField()
    gender = models.CharField(max_length=20)

    email = models.EmailField(max_length=254)
    country_code = models.CharField(max_length=10, default="+91")

    contact_no = models.CharField(max_length=15)
    alternate_no = models.CharField(max_length=15, blank=True, null=True)

    present_address = models.TextField()
    permanent_address = models.TextField()

    entity = models.CharField(max_length=100)
    department = models.CharField(max_length=100)

    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    sub_role = models.CharField(max_length=50, blank=True, null=True)

    emp_id = models.CharField(max_length=50, blank=True, null=True, unique=True)
    designation = models.CharField(max_length=100, blank=True, null=True)

    date_of_transport_avail = models.DateField(default=timezone.now)

    bus = models.ForeignKey("Bus", on_delete=models.SET_NULL, null=True, blank=True)
    stop = models.ForeignKey("Stop", on_delete=models.SET_NULL, null=True)

    working_type = models.CharField(max_length=50, choices=WORKING_TYPE_CHOICES)
    shift = models.CharField(max_length=10, choices=SHIFT_CHOICES, blank=True, null=True)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Pending')
    applied_at = models.DateTimeField(default=timezone.now)

    pass_no = models.CharField(max_length=20, unique=True, blank=True, null=True)

    # ✅ DEFAULT INACTIVE
    user_status = models.CharField(max_length=20, choices=USER_STATUS_CHOICES, default='Inactive')
    effective_date = models.DateField(blank=True, null=True)
    is_change_request = models.BooleanField(default=False)
    change_type = models.CharField(max_length=50, null=True, blank=True)
    form_number = models.PositiveIntegerField(unique=True, editable=False, null=True, blank=True)
    serial_number = models.PositiveIntegerField(unique=True, editable=False, null=True, blank=True)
    
    @classmethod
    def get_user_enrollment_status(cls, phone_number):
        """
        Get complete enrollment status for a user
        Returns: dict with status, enrollment object, and messages
        """
        result = {
            'can_enroll': True,
            'can_request_change': False,
            'has_pending': False,
            'has_active': False,
            'has_exited': False,
            'enrollment': None,
            'pending_enrollment': None,
            'message': '',
            'error': ''
        }
        
        # Get all enrollments for this phone
        enrollments = cls.objects.filter(contact_no=phone_number).order_by('-id')
        
        if not enrollments.exists():
            return result
        
        # Check for PENDING enrollment
        pending = enrollments.filter(status="Pending").first()
        if pending:
            result['has_pending'] = True
            result['pending_enrollment'] = pending
            result['can_enroll'] = False
            result['error'] = "You already have a pending enrollment request. Please wait for admin approval."
            return result
        
        # Check for ACCEPTED enrollment
        active = enrollments.filter(status="Accepted").first()
        if active:
            result['enrollment'] = active
            
            # Check if exit is approved
            exit_approved = ExitRequest.objects.filter(
                enrollment=active,
                status="Accepted"
            ).exists()
            
            if exit_approved:
                result['has_exited'] = True
                result['can_enroll'] = True
                result['message'] = "You have exited the transport service. You can re-apply."
            else:
                result['has_active'] = True
                result['can_request_change'] = True
                result['can_enroll'] = False
                result['error'] = "You already have an active enrollment. Use Change Request option."
        
        return result
    
    def get_status_display(self):
        """Get user-friendly status display for UI"""
        if self.status == "Pending":
            return {
                'class': 'pending',
                'text': 'Pending Approval',
                'message': 'Your enrollment is waiting for admin approval.',
                'icon': 'fa-clock'
            }
        elif self.status == "Accepted" and self.user_status == "Active":
            return {
                'class': 'active',
                'text': 'Active',
                'message': f'Your transport pass is active.',
                'icon': 'fa-check-circle',
                'pass_no': self.pass_no,
                'route': self.stop.bus.route_name if self.stop else 'N/A',
                'stop': self.stop.stop_name if self.stop else 'N/A'
            }
        elif self.status == "Accepted" and self.user_status == "Inactive":
            exit_exists = ExitRequest.objects.filter(enrollment=self, status="Accepted").exists()
            if exit_exists:
                return {
                    'class': 'exited',
                    'text': 'Exited',
                    'message': 'You have exited the transport service. You can re-apply.',
                    'icon': 'fa-door-open'
                }
            return {
                'class': 'inactive',
                'text': 'Inactive',
                'message': 'Your enrollment is inactive. Contact admin.',
                'icon': 'fa-ban'
            }
        elif self.status == "Rejected":
            return {
                'class': 'rejected',
                'text': 'Rejected',
                'message': 'Your enrollment was rejected. You can re-apply.',
                'icon': 'fa-times-circle'
            }
        return {
            'class': 'unknown',
            'text': 'Unknown',
            'message': 'Contact support.',
            'icon': 'fa-question-circle'
        }
        

    def save(self, *args, **kwargs):
        if not self.pk:  # Only when creating a new record
            # Get the last record with non-null form_number
            last_form = EnrollmentRequest.objects.filter(form_number__isnull=False).order_by('-form_number').first()
            last_serial = EnrollmentRequest.objects.filter(serial_number__isnull=False).order_by('-serial_number').first()
            
            if last_form and last_form.form_number is not None:
                self.form_number = last_form.form_number + 1
            else:
                self.form_number = 1
                
            if last_serial and last_serial.serial_number is not None:
                self.serial_number = last_serial.serial_number + 1
            else:
                self.serial_number = 1
                
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.form_number} - {self.name} - {self.role}"

    def __str__(self):
        return f"{self.form_number} - {self.name} - {self.role}"
    def __str__(self):
        return f"{self.name} - {self.role}"

# --------------------------
# 4️ Exit Request Model

# --------------------------
class ExitRequest(models.Model):
    STATUS_CHOICES = [('Pending', 'Pending'), ('Accepted', 'Accepted'), ('Rejected', 'Rejected')]

    enrollment = models.OneToOneField(
        EnrollmentRequest,
        on_delete=models.CASCADE,
        related_name='exit_record',
        null=True,
        blank=True
    )

    employee_name = models.CharField(max_length=100)
    dob = models.DateField()
    gender = models.CharField(max_length=20)
    contact_no = models.CharField(max_length=15)
    present_address = models.TextField()
    permanent_address = models.TextField()
    entity = models.CharField(max_length=100)
    department = models.CharField(max_length=100)
    designation = models.CharField(max_length=100)
    date_of_service_ends = models.DateField()
    stop = models.ForeignKey(Stop, on_delete=models.SET_NULL, null=True)
    bus_no = models.CharField(max_length=20)
    bus_pass_no = models.CharField(max_length=20)
    remarks = models.TextField(max_length=200,blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Pending')
    applied_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"{self.employee_name} - {self.status}"
    
    def save(self, *args, **kwargs):
     super().save(*args, **kwargs)

     if self.status == "Accepted" and self.enrollment:
        self.enrollment.user_status = "Inactive"
        self.enrollment.save()


class AdminUser(models.Model):
    username = models.CharField(max_length=50, unique=True)
    password_hash = models.CharField(max_length=128)  # store hashed password    
    full_name = models.CharField(max_length=100, blank=True, null=True)
    is_superadmin = models.BooleanField(default=False)  # main admin flag
    created_at = models.DateTimeField(default=timezone.now)

    

    def set_password(self, raw_password):
        self.password_hash = make_password(raw_password)

    def check_password(self, raw_password):
        return check_password(raw_password, self.password_hash)

    def __str__(self):
        return self.username
    
from django.db import models
from django.contrib.auth.models import User

class ActionLog(models.Model):
    action = models.TextField()
    performed_by = models.CharField(max_length=100)
    timestamp = models.DateTimeField(auto_now_add=True)
    def __str__(self):
        return f"{self.performed_by} - {self.action[:30]}"
    

from django.db import models

class FAQQuestion(models.Model):
    name = models.CharField(max_length=100)
    email = models.EmailField()
    question = models.TextField()
    asked_at = models.DateTimeField(auto_now_add=True)
    is_answered = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.name} - {self.question[:40]}"
    

from django.db import models
class EmployeeQuestion(models.Model):
    name = models.CharField(max_length=100)
    email = models.EmailField()
    question = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.email} - {self.question_text[:30]}"
    

import re
from django.db import transaction, IntegrityError
from django.db.models import Max
from django.dispatch import receiver
from django.db.models.signals import pre_save

@receiver(pre_save, sender=EnrollmentRequest)
def generate_pass_no(sender, instance, **kwargs):

    if instance.status == "Accepted" and not instance.pass_no:

        for attempt in range(5):  # retry 5 times
            try:
                with transaction.atomic():

                    last_pass = EnrollmentRequest.objects.exclude(
                        pass_no__isnull=True
                    ).exclude(
                        pass_no=""
                    ).aggregate(max_pass=Max("pass_no"))["max_pass"]

                    if last_pass:
                        digits = re.sub(r"\D", "", last_pass)
                        last_num = int(digits) if digits else 0
                    else:
                        last_num = 0

                    instance.pass_no = f"{last_num + 1:03d}"
                    return

            except IntegrityError:
                continue

class BusMergeLog(models.Model):
    source_bus = models.ForeignKey(Bus, on_delete=models.CASCADE, related_name="merged_from")
    target_bus = models.ForeignKey(Bus, on_delete=models.CASCADE, related_name="merged_into")
    affected_employees = models.IntegerField()
    merged_by = models.CharField(max_length=100)

    effective_date = models.DateField()   # 👈 NEW FIELD

    merged_at = models.DateTimeField(auto_now_add=True)
    _is_deleted = models.BooleanField(default=False) 

    def __str__(self):
        return f"{self.source_bus} → {self.target_bus}"
    
    
class ChangeRequest(models.Model):
    CHANGE_TYPES = [
        ('bus', 'Bus Change'),
        ('entity', 'Entity Change'),
    ]
    
    STATUS_CHOICES = [
        ('Pending', 'Pending'),
        ('Accepted', 'Accepted'),
        ('Rejected', 'Rejected'),
    ]
    
    # Link to original enrollment
    enrollment = models.ForeignKey(
        'EnrollmentRequest', 
        on_delete=models.CASCADE,
        related_name='change_requests'
    )
    
    # Change type
    change_type = models.CharField(max_length=20, choices=CHANGE_TYPES)
    
    # Store previous values (for reference)
    previous_entity = models.CharField(max_length=100, null=True, blank=True)
    previous_bus = models.ForeignKey('Bus', on_delete=models.SET_NULL, null=True, blank=True, related_name='previous_changes')
    previous_stop = models.ForeignKey('Stop', on_delete=models.SET_NULL, null=True, blank=True, related_name='previous_stop_changes')
    
    # Store new requested values
    new_entity = models.CharField(max_length=100, null=True, blank=True)
    new_bus = models.ForeignKey('Bus', on_delete=models.SET_NULL, null=True, blank=True, related_name='new_bus_changes')
    new_stop = models.ForeignKey('Stop', on_delete=models.SET_NULL, null=True, blank=True, related_name='new_stop_changes')
    
    # Status tracking
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Pending')
    requested_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    processed_by = models.CharField(max_length=100, null=True, blank=True)
    rejection_reason = models.TextField(null=True, blank=True)
    
    class Meta:
        ordering = ['-requested_at']
    
    def __str__(self):
        return f"{self.enrollment.name} - {self.change_type} change - {self.status}"
    
    
    import random
from django.db import models
from django.utils import timezone
from datetime import timedelta


class PasswordResetOTP(models.Model):
    user = models.ForeignKey("EmployeeUser", on_delete=models.CASCADE)
    otp = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)
    is_used = models.BooleanField(default=False)

    def is_expired(self):
        return timezone.now() > self.created_at + timedelta(minutes=10)

    def __str__(self):
        return f"{self.user.email} - {self.otp}"