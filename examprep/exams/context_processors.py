"""
exams/context_processors.py
"""
from .models import Subject


def site_context(request):
    return {
        'SITE_NAME': 'ExamPrep Science',
        'all_subjects_nav': Subject.objects.all()[:7],
    }
