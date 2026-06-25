"""
accounts/models.py

Custom User model for the Science Entrance Exam Prep platform.
We extend Django's AbstractUser rather than the default User so we
can attach exam-specific fields (phone, DOB, school, profile photo)
directly to the auth model, while still getting Django's built-in
password hashing, session handling, and permission system for free.
"""
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


def profile_photo_path(instance, filename):
    ext = filename.split('.')[-1]
    return f'profile_photos/user_{instance.pk or "new"}.{ext}'


class User(AbstractUser):
    """
    Custom user model.

    Roles:
      - student (default): can take exams, view own results/leaderboard
      - admin: full access to question bank, exam config, student mgmt
    """
    ROLE_CHOICES = (
        ('student', 'Student'),
        ('admin', 'Administrator'),
    )

    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default='student')
    phone_number = models.CharField(max_length=20, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    school_college = models.CharField(max_length=255, blank=True)
    profile_photo = models.ImageField(
        upload_to=profile_photo_path, blank=True, null=True
    )

    # Email verification
    is_email_verified = models.BooleanField(default=False)
    email_verification_token = models.CharField(max_length=100, blank=True)

    # Anti-abuse: admin can suspend a student account
    is_suspended = models.BooleanField(default=False)
    suspended_reason = models.CharField(max_length=255, blank=True)

    created_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"{self.get_full_name() or self.username} ({self.role})"

    @property
    def is_student(self):
        return self.role == 'student'

    @property
    def is_exam_admin(self):
        return self.role == 'admin' or self.is_staff or self.is_superuser


class StudentProfile(models.Model):
    """
    Additional, frequently-recomputed statistics for a student.
    Kept separate from User so heavy aggregate writes (updated after
    every exam) don't touch the auth table.
    """
    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name='student_profile'
    )
    total_exams_attempted = models.PositiveIntegerField(default=0)
    average_score = models.FloatField(default=0.0)
    best_score = models.FloatField(default=0.0)
    bookmarked_questions = models.ManyToManyField(
        'exams.Question', blank=True, related_name='bookmarked_by'
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Profile: {self.user.username}"

    def recalculate(self):
        """Recompute aggregate stats from the student's Result history."""
        from exams.models import Result
        results = Result.objects.filter(student=self.user)
        self.total_exams_attempted = results.count()
        if results.exists():
            self.average_score = results.aggregate(
                avg=models.Avg('percentage')
            )['avg'] or 0.0
            self.best_score = results.aggregate(
                best=models.Max('percentage')
            )['best'] or 0.0
        self.save()
