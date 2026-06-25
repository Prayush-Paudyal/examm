"""
accounts/forms.py
"""
import secrets
from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from .models import User


class RegistrationForm(UserCreationForm):
    full_name = forms.CharField(max_length=150, required=True, label="Full Name")
    email = forms.EmailField(required=True)
    phone_number = forms.CharField(max_length=20, required=True, label="Phone Number")
    date_of_birth = forms.DateField(
        required=True,
        widget=forms.DateInput(attrs={'type': 'date'}),
        label="Date of Birth",
    )
    school_college = forms.CharField(max_length=255, required=True, label="School / College")
    profile_photo = forms.ImageField(required=False)

    class Meta:
        model = User
        fields = [
            'username', 'full_name', 'email', 'phone_number',
            'date_of_birth', 'school_college', 'profile_photo',
            'password1', 'password2',
        ]

    def clean_email(self):
        email = self.cleaned_data['email'].lower().strip()
        if User.objects.filter(email=email).exists():
            raise ValidationError("An account with this email already exists.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        full_name = self.cleaned_data['full_name'].strip()
        parts = full_name.split(' ', 1)
        user.first_name = parts[0]
        user.last_name = parts[1] if len(parts) > 1 else ''
        user.email = self.cleaned_data['email']
        user.phone_number = self.cleaned_data['phone_number']
        user.date_of_birth = self.cleaned_data['date_of_birth']
        user.school_college = self.cleaned_data['school_college']
        user.profile_photo = self.cleaned_data.get('profile_photo')
        user.role = 'student'
        user.email_verification_token = secrets.token_urlsafe(32)
        if commit:
            user.save()
        return user


class ProfileEditForm(forms.ModelForm):
    class Meta:
        model = User
        fields = [
            'first_name', 'last_name', 'email', 'phone_number',
            'date_of_birth', 'school_college', 'profile_photo',
        ]
        widgets = {
            'date_of_birth': forms.DateInput(attrs={'type': 'date'}),
        }
