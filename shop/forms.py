from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import *

class LoginForm(AuthenticationForm):
    """Authenication form for login."""
    username = forms.CharField(widget=forms.TextInput(attrs={'class': 'form-control',
                                                             'placeholder': 'Username'}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={'class': 'form-control',
                                                                 'placeholder': 'Password'}))

class ContactForm(forms.ModelForm):
    """Contact page form."""

    class Meta:
        model = ContactMessage
        fields = ('name', 'email', 'subject', 'message')
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control mt-1', 'placeholder': 'Name'}),
            'email': forms.EmailInput(attrs={'class': 'form-control mt-1', 'placeholder': 'Email'}),
            'subject': forms.TextInput(attrs={'class': 'form-control mt-1', 'placeholder': 'Subject'}),
            'message': forms.Textarea(attrs={'class': 'form-control mt-1', 'placeholder': 'Message', 'rows': 8}),
        }


class RegisterForm(UserCreationForm):
    """Register user form."""

    password1 = forms.CharField(widget=forms.PasswordInput(attrs={'class': 'form-control',
                                                                  'placeholder': 'Password'}))
    password2 = forms.CharField(widget=forms.PasswordInput(attrs={'class': 'form-control',
                                                                  'placeholder': 'Confirm Password'}))

    class Meta:
        model = User
        fields = ('username', 'email')
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Username'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Email'}),
        }