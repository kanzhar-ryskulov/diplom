"""Журнал с разграничением доступа на уровне queryset и формы."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db import transaction
from django.http import HttpResponseBadRequest, HttpResponseForbidden
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.urls import reverse_lazy
from django.views.generic import ListView, CreateView, UpdateView, DeleteView
from accounts.utils import parse_positive_pk
from school.models import Student
from .forms import AttendanceForm, GradeForm
from .models import Attendance, Grade


def is_admin(user):
    return user.is_superuser or user.role == "admin"


def teacher_profile(user):
    try:
        return user.teacher_profile
    except AttributeError:
        return None


class JournalStaffMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return is_admin(self.request.user) or (self.request.user.role == "teacher" and teacher_profile(self.request.user) is not None)


class GradeListView(LoginRequiredMixin, ListView):
    model = Grade
    template_name = "journal/grade_list.html"
    context_object_name = "grades"
    paginate_by = 30

    def get_queryset(self):
        user = self.request.user
        queryset = Grade.objects.select_related("student__user", "student__school_class", "subject", "teacher__user")
        if is_admin(user):
            pass
        elif user.role == "teacher" and teacher_profile(user):
            teacher = teacher_profile(user)
            queryset = queryset.filter(teacher=teacher, student__school_class__in=teacher.school_classes.all(), subject__in=teacher.subjects.all())
        elif user.role == "student" and hasattr(user, "student_profile"):
            queryset = queryset.filter(student=user.student_profile)
        else:
            return queryset.none()
        class_id = parse_positive_pk(self.request.GET.get("class"))
        subject_id = parse_positive_pk(self.request.GET.get("subject"))
        if class_id and (is_admin(user) or (user.role == "teacher" and teacher_profile(user).school_classes.filter(pk=class_id).exists())):
            queryset = queryset.filter(student__school_class_id=class_id)
        if subject_id and (is_admin(user) or (user.role == "teacher" and teacher_profile(user).subjects.filter(pk=subject_id).exists())):
            queryset = queryset.filter(subject_id=subject_id)
        return queryset

    def get_context_data(self, **kwargs):
        from school.models import SchoolClass, Subject
        context = super().get_context_data(**kwargs)
        user = self.request.user
        if is_admin(user):
            context["classes"] = SchoolClass.objects.all()
            context["subjects"] = Subject.objects.all()
        elif user.role == "teacher" and teacher_profile(user):
            teacher = teacher_profile(user)
            context["classes"] = teacher.school_classes.all()
            context["subjects"] = teacher.subjects.all()
        else:
            context["classes"] = context["subjects"] = []
        context["can_edit"] = is_admin(user) or user.role == "teacher"
        return context


class TeacherGradeQuerysetMixin(JournalStaffMixin):
    def get_queryset(self):
        queryset = super().get_queryset().select_related("student__school_class", "student__user", "subject", "teacher__user")
        if is_admin(self.request.user):
            return queryset
        teacher = teacher_profile(self.request.user)
        return queryset.filter(teacher=teacher, student__school_class__in=teacher.school_classes.all(), subject__in=teacher.subjects.all())

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        if not is_admin(self.request.user):
            kwargs["teacher"] = teacher_profile(self.request.user)
        return kwargs


class GradeCreateView(JournalStaffMixin, CreateView):
    model = Grade
    form_class = GradeForm
    template_name = "journal/object_form.html"
    success_url = reverse_lazy("grade-list")
    extra_context = {"title": "Выставить оценку", "cancel_url": reverse_lazy("grade-list")}

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        if not is_admin(self.request.user):
            kwargs["teacher"] = teacher_profile(self.request.user)
        return kwargs

    def form_valid(self, form):
        if not is_admin(self.request.user):
            form.instance.teacher = teacher_profile(self.request.user)
        return super().form_valid(form)


class GradeUpdateView(TeacherGradeQuerysetMixin, UpdateView):
    model = Grade
    form_class = GradeForm
    template_name = "journal/object_form.html"
    success_url = reverse_lazy("grade-list")
    extra_context = {"title": "Редактировать оценку", "cancel_url": reverse_lazy("grade-list")}

    def form_valid(self, form):
        if not is_admin(self.request.user):
            form.instance.teacher = teacher_profile(self.request.user)
        return super().form_valid(form)


class GradeDeleteView(JournalStaffMixin, DeleteView):
    model = Grade
    template_name = "journal/confirm_delete.html"
    success_url = reverse_lazy("grade-list")
    extra_context = {"cancel_url": reverse_lazy("grade-list")}

    def get_queryset(self):
        queryset = super().get_queryset()
        if is_admin(self.request.user):
            return queryset
        teacher = teacher_profile(self.request.user)
        return queryset.filter(teacher=teacher, student__school_class__in=teacher.school_classes.all(), subject__in=teacher.subjects.all())


class AttendanceListView(LoginRequiredMixin, ListView):
    model = Attendance
    template_name = "journal/attendance_list.html"
    context_object_name = "records"
    paginate_by = 30

    def get_queryset(self):
        user = self.request.user
        queryset = Attendance.objects.select_related("student__user", "student__school_class", "subject")
        if is_admin(user):
            pass
        elif user.role == "teacher" and teacher_profile(user):
            teacher = teacher_profile(user)
            queryset = queryset.filter(student__school_class__in=teacher.school_classes.all(), subject__in=teacher.subjects.all())
        elif user.role == "student" and hasattr(user, "student_profile"):
            queryset = queryset.filter(student=user.student_profile)
        else:
            return queryset.none()

        class_id = parse_positive_pk(self.request.GET.get("class"))
        subject_id = parse_positive_pk(self.request.GET.get("subject"))
        if class_id and (is_admin(user) or (user.role == "teacher" and teacher_profile(user).school_classes.filter(pk=class_id).exists())):
            queryset = queryset.filter(student__school_class_id=class_id)
        if subject_id and (is_admin(user) or (user.role == "teacher" and teacher_profile(user).subjects.filter(pk=subject_id).exists())):
            queryset = queryset.filter(subject_id=subject_id)

        date_from = parse_date(self.request.GET.get("from", ""))
        date_to = parse_date(self.request.GET.get("to", ""))
        if date_from:
            queryset = queryset.filter(lesson_date__gte=date_from)
        if date_to:
            queryset = queryset.filter(lesson_date__lte=date_to)
        status = self.request.GET.get("status", "")
        if status in Attendance.Status.values:
            queryset = queryset.filter(status=status)

        ordering = self.request.GET.get("sort", "class")
        orderings = {
            "class": ("student__school_class__name", "-lesson_date", "student__user__last_name", "student__user__first_name"),
            "date": ("-lesson_date", "student__school_class__name", "student__user__last_name", "student__user__first_name"),
            "student": ("student__school_class__name", "student__user__last_name", "student__user__first_name", "-lesson_date"),
        }
        return queryset.order_by(*orderings.get(ordering, orderings["class"]))

    def get_context_data(self, **kwargs):
        from school.models import SchoolClass, Subject

        context = super().get_context_data(**kwargs)
        user = self.request.user
        if is_admin(user):
            context["attendance_classes"] = SchoolClass.objects.all()
            context["attendance_subjects"] = Subject.objects.all()
        elif user.role == "teacher" and teacher_profile(user):
            teacher = teacher_profile(user)
            context["attendance_classes"] = teacher.school_classes.all()
            context["attendance_subjects"] = teacher.subjects.all()
        else:
            context["attendance_classes"] = context["attendance_subjects"] = []
        context["attendance_filters"] = {
            "class": self.request.GET.get("class", ""),
            "subject": self.request.GET.get("subject", ""),
            "from": self.request.GET.get("from", ""),
            "to": self.request.GET.get("to", ""),
            "status": self.request.GET.get("status", ""),
            "sort": self.request.GET.get("sort", "class"),
        }
        context["attendance_statuses"] = Attendance.Status.choices
        return context


@login_required
def attendance_batch(request):
    """Enter or update attendance for every student in one class at once."""
    user = request.user
    if not (is_admin(user) or user.role == "teacher"):
        return HttpResponseForbidden()
    from school.models import SchoolClass, Subject

    teacher = teacher_profile(user) if user.role == "teacher" else None
    classes = teacher.school_classes.all() if teacher else SchoolClass.objects.all()
    subjects = teacher.subjects.all() if teacher else Subject.objects.all()
    class_id = request.POST.get("school_class") or request.GET.get("school_class", "")
    subject_id = request.POST.get("subject") or request.GET.get("subject", "")
    date_raw = request.POST.get("lesson_date") or request.GET.get("lesson_date", "")
    school_class = classes.filter(pk=parse_positive_pk(class_id)).first() if parse_positive_pk(class_id) else None
    subject = subjects.filter(pk=parse_positive_pk(subject_id)).first() if parse_positive_pk(subject_id) else None
    try:
        lesson_date = parse_date(date_raw) if date_raw else None
    except ValueError:
        lesson_date = None

    if request.method == "POST":
        if not school_class or not subject or not lesson_date:
            return HttpResponseBadRequest("Выберите доступные класс, предмет и дату.")
        students = list(Student.objects.filter(school_class=school_class).select_related("user").order_by("user__last_name", "user__first_name"))
        submitted = {}
        for student in students:
            status = request.POST.get(f"status_{student.pk}", "")
            if status not in Attendance.Status.values:
                return HttpResponseBadRequest("Выберите корректный статус для каждого ученика.")
            submitted[student.pk] = status
        with transaction.atomic():
            for student in students:
                Attendance.objects.update_or_create(
                    student=student,
                    subject=subject,
                    lesson_date=lesson_date,
                    defaults={"status": submitted[student.pk]},
                )
        messages.success(request, f"Посещаемость сохранена: {len(students)} учеников, {school_class}, {lesson_date:%d.%m.%Y}.")
        return redirect("attendance-list")

    roster = []
    if school_class and subject and lesson_date:
        existing = {
            record.student_id: record.status
            for record in Attendance.objects.filter(student__school_class=school_class, subject=subject, lesson_date=lesson_date)
        }
        roster = [
            {"student": student, "status": existing.get(student.pk, Attendance.Status.PRESENT)}
            for student in Student.objects.filter(school_class=school_class).select_related("user").order_by("user__last_name", "user__first_name")
        ]
    return render(request, "journal/attendance_batch.html", {
        "classes": classes.order_by("name"),
        "subjects": subjects.order_by("name"),
        "selected_class": school_class,
        "selected_subject": subject,
        "selected_date": lesson_date or timezone.localdate(),
        "roster": roster,
        "attendance_statuses": Attendance.Status.choices,
    })


@login_required
def grade_batch(request):
    """Enter grades for a whole class in one submission."""
    user = request.user
    if not (is_admin(user) or (user.role == "teacher" and teacher_profile(user))):
        return HttpResponseForbidden()
    from school.models import SchoolClass, Subject, Teacher

    teacher = teacher_profile(user) if user.role == "teacher" else None
    classes = teacher.school_classes.all() if teacher else SchoolClass.objects.all()
    subjects = teacher.subjects.all() if teacher else Subject.objects.all()
    class_value = request.POST.get("school_class") or request.GET.get("school_class", "")
    subject_value = request.POST.get("subject") or request.GET.get("subject", "")
    date_raw = request.POST.get("grade_date") or request.GET.get("grade_date", "")
    grade_type = request.POST.get("grade_type") or request.GET.get("grade_type", Grade.GradeType.CURRENT)
    teacher_value = request.POST.get("teacher") or request.GET.get("teacher", "")
    class_id, subject_id = parse_positive_pk(class_value), parse_positive_pk(subject_value)
    school_class = classes.filter(pk=class_id).first() if class_id else None
    subject = subjects.filter(pk=subject_id).first() if subject_id else None
    available_teachers = Teacher.objects.filter(school_classes=school_class, subjects=subject).select_related("user").distinct() if school_class and subject else Teacher.objects.none()
    selected_teacher = teacher if teacher else (available_teachers.filter(pk=parse_positive_pk(teacher_value)).first() if parse_positive_pk(teacher_value) else None)
    try:
        grade_date = parse_date(date_raw) if date_raw else None
    except ValueError:
        grade_date = None
    if grade_type not in Grade.GradeType.values:
        grade_type = ""

    if request.method == "POST":
        if not school_class or not subject or not grade_date or not grade_type or not selected_teacher:
            return HttpResponseBadRequest("Выберите доступные класс, предмет, учителя, дату и тип оценки.")
        students = list(Student.objects.filter(school_class=school_class).select_related("user").order_by("user__last_name", "user__first_name"))
        submitted = {}
        for student in students:
            value = request.POST.get(f"grade_{student.pk}", "")
            if value and value not in {"2", "3", "4", "5"}:
                return HttpResponseBadRequest("Выберите оценку от 2 до 5 или оставьте поле пустым.")
            submitted[student.pk] = value
        saved_count = 0
        with transaction.atomic():
            for student in students:
                value = submitted[student.pk]
                if not value:
                    continue
                grade = Grade.objects.filter(
                    student=student, subject=subject, date=grade_date, grade_type=grade_type,
                ).order_by("-pk").first()
                if grade is None:
                    grade = Grade(student=student, subject=subject, date=grade_date, grade_type=grade_type)
                grade.value = int(value)
                grade.teacher = selected_teacher
                grade.save()
                saved_count += 1
        messages.success(request, f"Оценки сохранены: {saved_count} из {len(students)} учеников, {school_class}, {grade_date:%d.%m.%Y}.")
        return redirect("grade-list")

    roster = []
    if school_class and subject and grade_date and grade_type:
        existing = {}
        for grade in Grade.objects.filter(
            student__school_class=school_class, subject=subject, date=grade_date, grade_type=grade_type,
        ).order_by("student_id", "-pk"):
            existing.setdefault(grade.student_id, grade.value)
        roster = [
            {"student": student, "value": existing.get(student.pk, "")}
            for student in Student.objects.filter(school_class=school_class).select_related("user").order_by("user__last_name", "user__first_name")
        ]
    return render(request, "journal/grade_batch.html", {
        "classes": classes.order_by("name"),
        "subjects": subjects.order_by("name"),
        "selected_class": school_class,
        "selected_subject": subject,
        "available_teachers": available_teachers,
        "selected_teacher": selected_teacher,
        "selected_date": grade_date or timezone.localdate(),
        "selected_grade_type": grade_type,
        "grade_types": Grade.GradeType.choices,
        "roster": roster,
    })


class AttendanceManageMixin(JournalStaffMixin):
    def get_queryset(self):
        queryset = super().get_queryset().select_related("student__school_class", "student__user", "subject")
        if is_admin(self.request.user):
            return queryset
        teacher = teacher_profile(self.request.user)
        return queryset.filter(student__school_class__in=teacher.school_classes.all(), subject__in=teacher.subjects.all())

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        if not is_admin(self.request.user):
            kwargs["teacher"] = teacher_profile(self.request.user)
        return kwargs


class AttendanceCreateView(AttendanceManageMixin, CreateView):
    model = Attendance
    form_class = AttendanceForm
    template_name = "journal/object_form.html"
    success_url = reverse_lazy("attendance-list")
    extra_context = {"title": "Отметить посещаемость", "cancel_url": reverse_lazy("attendance-list")}


class AttendanceUpdateView(AttendanceManageMixin, UpdateView):
    model = Attendance
    form_class = AttendanceForm
    template_name = "journal/object_form.html"
    success_url = reverse_lazy("attendance-list")
    extra_context = {"title": "Редактировать посещаемость", "cancel_url": reverse_lazy("attendance-list")}


class AttendanceDeleteView(AttendanceManageMixin, DeleteView):
    model = Attendance
    template_name = "journal/confirm_delete.html"
    success_url = reverse_lazy("attendance-list")
    extra_context = {"cancel_url": reverse_lazy("attendance-list")}
