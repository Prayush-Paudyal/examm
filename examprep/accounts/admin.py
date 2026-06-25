from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User, StudentProfile


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = (
        'username', 'email', 'role', 'school_college',
        'is_suspended', 'is_email_verified', 'date_joined',
    )
    list_filter = ('role', 'is_suspended', 'is_email_verified')
    search_fields = ('username', 'email', 'first_name', 'last_name', 'phone_number')
    actions = ['suspend_users', 'unsuspend_users']

    fieldsets = UserAdmin.fieldsets + (
        ('Exam Platform Info', {
            'fields': (
                'role', 'phone_number', 'date_of_birth', 'school_college',
                'profile_photo', 'is_email_verified', 'is_suspended', 'suspended_reason',
            )
        }),
    )

    @admin.action(description="Suspend selected students")
    def suspend_users(self, request, queryset):
        queryset.update(is_suspended=True)

    @admin.action(description="Unsuspend selected students")
    def unsuspend_users(self, request, queryset):
        queryset.update(is_suspended=False, suspended_reason='')


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'total_exams_attempted', 'average_score', 'best_score')
    search_fields = ('user__username', 'user__email')
