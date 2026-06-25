"""
core/views.py
"""
from django.contrib import messages
from django.shortcuts import render, redirect
from exams.models import Subject, Exam


def home_view(request):
    subjects = Subject.objects.all()[:7]
    featured_exams = Exam.objects.filter(is_published=True)[:6]
    return render(request, 'core/home.html', {
        'subjects': subjects, 'featured_exams': featured_exams,
    })


def about_view(request):
    return render(request, 'core/about.html')


def contact_view(request):
    if request.method == 'POST':
        # In production: send email / save ContactMessage model.
        messages.success(request, "Thanks for reaching out! We'll get back to you soon.")
        return redirect('core:contact')
    return render(request, 'core/contact.html')
