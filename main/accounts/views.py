"""Представления аутентификации и профиля."""
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.views import LoginView
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Avg
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.generic import FormView, UpdateView
from django.urls import reverse
from .forms import ProfileForm, StudentAccountForm
from .models import LoginAttempt
from journal.models import Attendance, Grade
from schedule.models import Lesson
from school.models import SchoolClass, Student, Teacher


class RateLimitedLoginView(LoginView):
    """Limit repeated guesses per remote address and normalized username."""
    attempt_limit = 8
    window = timedelta(minutes=15)
    lockout = timedelta(minutes=15)

    def throttle_key(self):
        remote_addr = self.request.META.get("REMOTE_ADDR", "")
        username = self.request.POST.get("username", "").strip().casefold()[:150]
        return salted_hmac(
            "edupage.login.throttle",
            f"{remote_addr}:{username}",
            secret=settings.SECRET_KEY,
            algorithm="sha256",
        ).hexdigest()

    def post(self, request, *args, **kwargs):
        self.request = request
        key = self.throttle_key()
        attempt = LoginAttempt.objects.filter(pk=key).only("blocked_until").first()
        if attempt and attempt.blocked_until and attempt.blocked_until > timezone.now():
            form = self.get_form()
            form.add_error(None, "Слишком много неудачных попыток. Попробуйте войти через 15 минут.")
            return self.render_to_response(self.get_context_data(form=form), status=429)
        return super().post(request, *args, **kwargs)

    @transaction.atomic
    def record_failure(self, key):
        now = timezone.now()
        attempt, _ = LoginAttempt.objects.get_or_create(
            key=key,
            defaults={"window_started_at": now},
        )
        attempt = LoginAttempt.objects.select_for_update().get(pk=key)
        if now - attempt.window_started_at >= self.window:
            attempt.attempts = 0
            attempt.window_started_at = now
            attempt.blocked_until = None
        attempt.attempts += 1
        if attempt.attempts >= self.attempt_limit:
            attempt.blocked_until = now + self.lockout
        attempt.save(update_fields=["attempts", "window_started_at", "blocked_until"])
        LoginAttempt.objects.filter(window_started_at__lt=now - timedelta(days=2)).delete()

    def form_invalid(self, form):
        self.record_failure(self.throttle_key())
        return super().form_invalid(form)

    def form_valid(self, form):
        LoginAttempt.objects.filter(pk=self.throttle_key()).delete()
        return super().form_valid(form)


class ProfileView(LoginRequiredMixin, UpdateView):
    form_class = ProfileForm
    template_name = "accounts/profile.html"

    def get_object(self, queryset=None):
        return self.request.user

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        if user.is_superuser or user.role == "admin":
            context["dashboard_stats"] = [
                {"label": "Ученики", "value": Student.objects.count(), "icon": "bi-people", "color": "blue"},
                {"label": "Классы", "value": SchoolClass.objects.count(), "icon": "bi-diagram-3", "color": "teal"},
                {"label": "Учителя", "value": Teacher.objects.count(), "icon": "bi-person-workspace", "color": "violet"},
                {"label": "Уроки", "value": Lesson.objects.count(), "icon": "bi-calendar-week", "color": "amber"},
            ]
        elif user.role == "teacher":
            try:
                teacher = user.teacher_profile
            except Teacher.DoesNotExist:
                teacher = None
            if teacher:
                context["dashboard_stats"] = [
                    {"label": "Мои классы", "value": teacher.school_classes.count(), "icon": "bi-people", "color": "blue"},
                    {"label": "Мои предметы", "value": teacher.subjects.count(), "icon": "bi-book", "color": "teal"},
                    {"label": "Оценки выставлены", "value": Grade.objects.filter(teacher=teacher).count(), "icon": "bi-journal-check", "color": "violet"},
                ]
        elif user.role == "student":
            try:
                student = user.student_profile
            except Student.DoesNotExist:
                student = None
            if student:
                records = Attendance.objects.filter(student=student)
                context["student_summary"] = {
                    "average": Grade.objects.filter(student=student).aggregate(value=Avg("value"))["value"],
                    "grades_count": Grade.objects.filter(student=student).count(),
                    "present_count": records.filter(status=Attendance.Status.PRESENT).count(),
                    "absent_count": records.filter(status=Attendance.Status.ABSENT).count(),
                }
                context["latest_grades"] = Grade.objects.filter(student=student).select_related("subject", "teacher__user")[:5]
                context["today_lessons"] = Lesson.objects.filter(
                    school_class=student.school_class,
                    weekday=timezone.localdate().weekday(),
                ).select_related("subject", "teacher__user")
                context["student_class"] = student.school_class
        return context

    def get_success_url(self):
        return reverse("profile")


class StudentAccountSettingsView(LoginRequiredMixin, FormView):
    form_class = StudentAccountForm
    template_name = "accounts/student_account_settings.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.role != "student":
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        user = self.request.user
        user.username = form.cleaned_data["username"]
        if form.cleaned_data["new_password1"]:
            user.set_password(form.cleaned_data["new_password1"])
        user.save(update_fields=["username", "password"] if form.cleaned_data["new_password1"] else ["username"])
        update_session_auth_hash(self.request, user)
        messages.success(self.request, "Данные для входа обновлены.")
        return super().form_valid(form)

    def get_success_url(self):
        return reverse("student-account-settings")
