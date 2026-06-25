"""
exams/models.py

Core database schema for the exam platform:
Subject -> Chapter -> Question -> Option
Exam -> ExamQuestion (snapshot of questions used in a specific exam)
StudentAnswer (one row per question the student answered)
Result (final summary per student per exam attempt)
Leaderboard (denormalized ranking table, rebuilt periodically)
ActivityLog (admin dashboard "recent activity" + anti-cheat audit trail)
"""
from django.conf import settings
from django.db import models
from django.utils import timezone


class Subject(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True)
    icon_class = models.CharField(
        max_length=50, blank=True, help_text="e.g. bi-atom (Bootstrap icon class)"
    )
    description = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order', 'name']

    def __str__(self):
        return self.name


class Chapter(models.Model):
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name='chapters')
    name = models.CharField(max_length=150)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['subject', 'order', 'name']
        unique_together = ('subject', 'name')

    def __str__(self):
        return f"{self.subject.name} - {self.name}"


class Question(models.Model):
    DIFFICULTY_CHOICES = (
        ('easy', 'Easy'),
        ('medium', 'Medium'),
        ('hard', 'Hard'),
    )

    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name='questions')
    chapter = models.ForeignKey(Chapter, on_delete=models.CASCADE, related_name='questions')
    text = models.TextField()
    difficulty = models.CharField(max_length=10, choices=DIFFICULTY_CHOICES, default='medium')
    marks = models.PositiveIntegerField(default=1)
    negative_marks = models.FloatField(default=0)
    explanation = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.text[:60]

    @property
    def correct_option(self):
        return self.options.filter(is_correct=True).first()


class Option(models.Model):
    LABEL_CHOICES = (('A', 'A'), ('B', 'B'), ('C', 'C'), ('D', 'D'))

    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name='options')
    label = models.CharField(max_length=1, choices=LABEL_CHOICES)
    text = models.CharField(max_length=500)
    is_correct = models.BooleanField(default=False)

    class Meta:
        ordering = ['label']
        unique_together = ('question', 'label')

    def __str__(self):
        return f"{self.label}: {self.text[:40]}"


class Exam(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    subjects = models.ManyToManyField(Subject, related_name='exams', blank=True)
    chapters = models.ManyToManyField(Chapter, related_name='exams', blank=True)
    is_mixed_entrance = models.BooleanField(
        default=False, help_text="Mixed Entrance Practice Set pulling from all subjects"
    )

    total_questions = models.PositiveIntegerField(default=40)
    duration_minutes = models.PositiveIntegerField(default=60)
    total_marks = models.PositiveIntegerField(default=40)
    pass_percentage = models.FloatField(default=40.0)

    shuffle_questions = models.BooleanField(default=True)
    allow_reattempt = models.BooleanField(default=False)

    is_published = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title

    def question_pool(self):
        """All questions eligible to be drawn into this exam."""
        qs = Question.objects.filter(is_active=True)
        if self.is_mixed_entrance:
            return qs
        if self.chapters.exists():
            return qs.filter(chapter__in=self.chapters.all())
        return qs.filter(subject__in=self.subjects.all())


class ExamAttempt(models.Model):
    """
    One row per time a student starts an exam. Holds the randomized
    question order and enforces single-attempt / anti-cheat state.
    This is the object the timer and exam-taking views operate on.
    """
    STATUS_CHOICES = (
        ('in_progress', 'In Progress'),
        ('submitted', 'Submitted'),
        ('auto_submitted', 'Auto-Submitted (time/violations)'),
        ('terminated', 'Terminated (cheating)'),
    )

    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='attempts')
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='exam_attempts'
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='in_progress')
    current_question_index = models.PositiveIntegerField(default=0)
    started_at = models.DateTimeField(auto_now_add=True)
    ends_at = models.DateTimeField()
    submitted_at = models.DateTimeField(null=True, blank=True)
    violation_count = models.PositiveIntegerField(default=0)

    class Meta:
        # A student may only have ONE attempt per exam unless admin
        # explicitly resets it (see StudentProfile / admin action).
        unique_together = ('exam', 'student')
        ordering = ['-started_at']

    def __str__(self):
        return f"{self.student} -> {self.exam} ({self.status})"

    @property
    def time_remaining_seconds(self):
        remaining = (self.ends_at - timezone.now()).total_seconds()
        return max(0, int(remaining))

    @property
    def is_active(self):
        return self.status == 'in_progress' and self.time_remaining_seconds > 0


class ExamQuestion(models.Model):
    """
    Snapshot linking an ExamAttempt to the specific questions drawn
    for it, in the locked randomized order the student will see them.
    Storing this per-attempt (not per-Exam) is what makes "question
    order randomized per student" possible while still letting us
    enforce one-way navigation.
    """
    attempt = models.ForeignKey(ExamAttempt, on_delete=models.CASCADE, related_name='exam_questions')
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    order = models.PositiveIntegerField()

    class Meta:
        ordering = ['attempt', 'order']
        unique_together = ('attempt', 'order')


class StudentAnswer(models.Model):
    """
    One row per question the student has answered (or skipped).
    Once created, selected_option cannot be changed by the student
    (enforced in the view layer, not just the UI) -- this is what
    implements "no revisiting / no editing".
    """
    attempt = models.ForeignKey(ExamAttempt, on_delete=models.CASCADE, related_name='answers')
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    selected_option = models.ForeignKey(Option, on_delete=models.SET_NULL, null=True, blank=True)
    is_correct = models.BooleanField(null=True)
    marks_awarded = models.FloatField(default=0)
    answered_at = models.DateTimeField(auto_now_add=True)
    time_taken_seconds = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = ('attempt', 'question')

    def __str__(self):
        return f"{self.attempt} - Q{self.question_id}"


class Result(models.Model):
    attempt = models.OneToOneField(ExamAttempt, on_delete=models.CASCADE, related_name='result')
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='results'
    )
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='results')

    total_questions = models.PositiveIntegerField()
    correct_count = models.PositiveIntegerField(default=0)
    wrong_count = models.PositiveIntegerField(default=0)
    skipped_count = models.PositiveIntegerField(default=0)
    total_marks_obtained = models.FloatField(default=0)
    percentage = models.FloatField(default=0)
    rank = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-total_marks_obtained']

    def __str__(self):
        return f"Result: {self.student} - {self.exam} ({self.percentage:.1f}%)"

    def subject_wise_breakdown(self):
        """Returns {subject_name: {'correct': n, 'total': n}} for charts."""
        breakdown = {}
        answers = self.attempt.answers.select_related('question__subject')
        for ans in answers:
            subj = ans.question.subject.name
            breakdown.setdefault(subj, {'correct': 0, 'total': 0})
            breakdown[subj]['total'] += 1
            if ans.is_correct:
                breakdown[subj]['correct'] += 1
        return breakdown


class Leaderboard(models.Model):
    PERIOD_CHOICES = (('weekly', 'Weekly'), ('monthly', 'Monthly'), ('all_time', 'All Time'))

    period = models.CharField(max_length=10, choices=PERIOD_CHOICES)
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, null=True, blank=True)
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    score = models.FloatField(default=0)
    rank = models.PositiveIntegerField()
    period_start = models.DateField()
    period_end = models.DateField()
    generated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['period', 'rank']

    def __str__(self):
        return f"{self.period} #{self.rank}: {self.student}"


class ActivityLog(models.Model):
    ACTION_CHOICES = (
        ('login', 'Login'),
        ('logout', 'Logout'),
        ('register', 'Registration'),
        ('exam_start', 'Exam Started'),
        ('exam_submit', 'Exam Submitted'),
        ('cheat_warning', 'Anti-Cheat Warning'),
        ('cheat_terminate', 'Exam Terminated (Cheating)'),
        ('other', 'Other'),
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    action = models.CharField(max_length=20, choices=ACTION_CHOICES, default='other')
    detail = models.CharField(max_length=255, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.created_at:%Y-%m-%d %H:%M}] {self.user}: {self.action}"
