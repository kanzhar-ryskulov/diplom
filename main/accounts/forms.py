"""Формы регистрации и редактирования профиля."""
from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import UserCreationForm, UserChangeForm
from django.core.exceptions import ValidationError
from .models import User


class UserCreateForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email", "role", "avatar")


class UserUpdateForm(UserChangeForm):
    password = None

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email", "role", "avatar")


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "avatar")


class StudentAccountForm(forms.Form):
    username = forms.CharField(label="Логин", max_length=150)
    current_password = forms.CharField(label="Текущий пароль", widget=forms.PasswordInput)
    new_password1 = forms.CharField(label="Новый пароль", required=False, widget=forms.PasswordInput)
    new_password2 = forms.CharField(label="Повторите новый пароль", required=False, widget=forms.PasswordInput)

    def __init__(self, *args, user, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self.fields["username"].initial = user.username

    def clean_current_password(self):
        password = self.cleaned_data["current_password"]
        if not self.user.check_password(password):
            raise ValidationError("Текущий пароль указан неверно.")
        return password

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if self.user.__class__.objects.exclude(pk=self.user.pk).filter(username__iexact=username).exists():
            raise ValidationError("Этот логин уже занят.")
        return username

    def clean(self):
        cleaned = super().clean()
        new_password = cleaned.get("new_password1")
        repeat = cleaned.get("new_password2")
        if new_password or repeat:
            if new_password != repeat:
                self.add_error("new_password2", "Пароли не совпадают.")
            elif new_password:
                try:
                    password_validation.validate_password(new_password, self.user)
                except ValidationError as error:
                    self.add_error("new_password1", error)
        return cleaned
