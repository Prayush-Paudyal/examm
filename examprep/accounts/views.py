"""
accounts/views.py
"""
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.mail import send_mail
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse_lazy
from django.conf import settings

from .forms import RegistrationForm, ProfileEditForm
from .models import User, StudentProfile


def register_view(request):
    if request.user.is_authenticated:
        return redirect('exams:dashboard')

    if request.method == 'POST':
        form = RegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            user = form.save()
            StudentProfile.objects.create(user=user)

            # Send (console-logged in dev) email verification link
            verify_url = request.build_absolute_uri(
                f"/accounts/verify-email/{user.email_verification_token}/"
            )
            send_mail(
                subject="Verify your ExamPrep account",
                message=f"Hi {user.first_name}, please verify your email: {verify_url}",
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=True,
            )
            messages.success(
                request,
                "Account created! Please check your email to verify your account, "
                "then log in."
            )
            return redirect('accounts:login')
    else:
        form = RegistrationForm()

    return render(request, 'accounts/register.html', {'form': form})


def verify_email_view(request, token):
    user = User.objects.filter(email_verification_token=token).first()
    if user and not user.is_email_verified:
        user.is_email_verified = True
        user.email_verification_token = ''
        user.save()
        messages.success(request, "Email verified successfully. You can now log in.")
    else:
        messages.error(request, "Invalid or expired verification link.")
    return redirect('accounts:login')


class ExamPrepLoginView(LoginView):
    """
    Custom login view: blocks suspended accounts with a clear message
    instead of a generic auth failure.
    """
    template_name = 'accounts/login.html'

    def form_valid(self, form):
        user = form.get_user()
        if user.is_suspended:
            messages.error(
                self.request,
                "Your account has been suspended. Contact the administrator."
            )
            return self.form_invalid(form)
        return super().form_valid(form)


def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect('core:home')


@login_required
def profile_view(request):
    if request.method == 'POST':
        form = ProfileEditForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated successfully.")
            return redirect('accounts:profile')
    else:
        form = ProfileEditForm(instance=request.user)

    profile, _ = StudentProfile.objects.get_or_create(user=request.user)
    return render(request, 'accounts/profile.html', {'form': form, 'profile': profile})
