
from django import forms
from django.contrib.auth.forms import AuthenticationForm


class LoginDosenForm(AuthenticationForm):
    username = forms.CharField(
        label="NIP",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Masukkan NIP Anda",
            "autofocus": True,
        })
    )

    password = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(attrs={
            "class": "form-control",
            "placeholder": "Masukkan password",
        })
    )
