"""Администраторский CRUD школьных справочников и профилей."""
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Case, IntegerField, Min, Q, Value, When
from django.db.models.deletion import ProtectedError
from django.http import HttpResponseRedirect
from django.urls import reverse, reverse_lazy
from django.views.generic import ListView, CreateView, UpdateView, DeleteView, FormView
from accounts.mixins import AdminRequiredMixin
from accounts.utils import parse_positive_pk
from django.shortcuts import get_object_or_404
from accounts.forms import UserCreateForm, UserUpdateForm
from .models import SchoolClass, Student, Subject, Teacher
from .forms import SchoolClassForm, SubjectForm, TeacherForm, StudentForm

User = get_user_model()


def ordered_school_classes():
    """Sort labels like 7А, 8А, 10А numerically instead of alphabetically."""
    import re

    def class_key(school_class):
        match = re.search(r"(\d+)\s*([А-ЯA-Z]?)", school_class.name, re.IGNORECASE)
        if not match:
            return (999, "", school_class.name.casefold())
        return (int(match.group(1)), match.group(2).casefold(), school_class.name.casefold())

    return sorted(SchoolClass.objects.all(), key=class_key)


def class_order_case(field_name):
    classes = ordered_school_classes()
    return Case(
        *[When(**{field_name: item.pk}, then=Value(index)) for index, item in enumerate(classes)],
        default=Value(len(classes)),
        output_field=IntegerField(),
    )


class AdminListView(LoginRequiredMixin, AdminRequiredMixin, ListView):
    paginate_by = 20
    template_name = "school/object_list.html"
    context_object_name = "objects"
    title = "Записи"
    create_url = "#"
    search_fields = ()

    def get_queryset(self):
        queryset = super().get_queryset()
        query = self.request.GET.get("q", "").strip()[:100]
        if query and self.search_fields:
            lookup = Q()
            for field in self.search_fields:
                lookup |= Q(**{f"{field}__icontains": query})
            queryset = queryset.filter(lookup)
            if self.model in (Teacher, Student):
                queryset = queryset.distinct()
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            title=self.title,
            create_url=self.create_url,
            search_query=self.request.GET.get("q", ""),
            filter_class_id=self.request.GET.get("class", ""),
            filter_subject_id=self.request.GET.get("subject", ""),
            sort_order=self.request.GET.get("sort", "class"),
        )
        return context


class SchoolClassList(AdminListView):
    model = SchoolClass
    title = "Классы"
    create_url = "class-create"
    search_fields = ("name", "homeroom_teacher__user__first_name", "homeroom_teacher__user__last_name")
    def get_queryset(self): return SchoolClass.objects.select_related("homeroom_teacher__user")

class SubjectList(AdminListView):
    model = Subject
    title = "Предметы"
    create_url = "subject-create"
    search_fields = ("name",)

class TeacherList(AdminListView):
    model = Teacher
    title = "Учителя"
    create_url = "teacher-create"
    search_fields = ("user__first_name", "user__last_name", "user__username", "user__email", "subjects__name")
    sort_options = (("class", "Сначала класс"), ("subject", "По предмету"), ("name", "По фамилии"), ("username", "По логину"))

    def get_queryset(self):
        queryset = super().get_queryset().select_related("user").prefetch_related("subjects", "school_classes")
        class_id = parse_positive_pk(self.request.GET.get("class"))
        subject_id = parse_positive_pk(self.request.GET.get("subject"))
        if class_id and SchoolClass.objects.filter(pk=class_id).exists():
            queryset = queryset.filter(school_classes__pk=class_id)
        if subject_id and Subject.objects.filter(pk=subject_id).exists():
            queryset = queryset.filter(subjects__pk=subject_id)
        sort_order = self.request.GET.get("sort", "class")
        if sort_order == "name":
            return queryset.order_by("user__last_name", "user__first_name", "user__username")
        if sort_order == "username":
            return queryset.order_by("user__username")
        if sort_order == "subject":
            return queryset.annotate(first_subject=Min("subjects__name")).order_by(
                "first_subject", "user__last_name", "user__first_name", "user__username"
            )
        class_rank = class_order_case("school_classes__pk")
        return queryset.annotate(first_class_rank=Min(class_rank)).order_by(
            "first_class_rank", "user__last_name", "user__first_name", "user__username"
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["filter_classes"] = ordered_school_classes()
        context["filter_subjects"] = Subject.objects.order_by("name")
        context["sort_options"] = self.sort_options
        return context

class StudentList(AdminListView):
    model = Student
    title = "Ученики"
    create_url = "student-create"
    search_fields = ("user__first_name", "user__last_name", "user__username", "user__email", "school_class__name")
    sort_options = (("class", "Сначала класс"), ("name", "По фамилии"), ("username", "По логину"))

    def get_queryset(self):
        queryset = super().get_queryset().select_related("user", "school_class")
        class_id = parse_positive_pk(self.request.GET.get("class"))
        if class_id and SchoolClass.objects.filter(pk=class_id).exists():
            queryset = queryset.filter(school_class_id=class_id)
        sort_order = self.request.GET.get("sort", "class")
        if sort_order == "name":
            return queryset.order_by("user__last_name", "user__first_name", "user__username")
        if sort_order == "username":
            return queryset.order_by("user__username")
        return queryset.annotate(class_rank=class_order_case("school_class_id")).order_by(
            "class_rank", "user__last_name", "user__first_name", "user__username"
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["filter_classes"] = ordered_school_classes()
        context["sort_options"] = self.sort_options
        return context

class UserList(AdminListView):
    model = User
    title = "Пользователи"
    create_url = "user-create"
    search_fields = ("first_name", "last_name", "username", "email")


class ObjectCreate(LoginRequiredMixin, AdminRequiredMixin, CreateView):
    template_name = "school/object_form.html"
    success_url = reverse_lazy("class-list")
    page_title = "Добавление записи"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = self.page_title
        context["cancel_url"] = self.success_url
        return context

class ObjectUpdate(LoginRequiredMixin, AdminRequiredMixin, UpdateView):
    template_name = "school/object_form.html"
    success_url = reverse_lazy("class-list")
    page_title = "Редактирование записи"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = self.page_title
        context["cancel_url"] = self.success_url
        return context

class ObjectDelete(LoginRequiredMixin, AdminRequiredMixin, DeleteView):
    template_name = "school/object_confirm_delete.html"
    success_url = reverse_lazy("class-list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["cancel_url"] = self.success_url
        return context

    def form_valid(self, form):
        try:
            return super().form_valid(form)
        except ProtectedError as error:
            count = len(error.protected_objects)
            if isinstance(self.object, SchoolClass):
                student_count = self.object.students.count()
                detail = f"Сначала переведите учеников в другой класс. Сейчас в классе: {student_count}."
            else:
                detail = "Сначала перенесите или отвяжите связанные записи, затем повторите удаление."
            messages.error(
                self.request,
                f"Нельзя удалить «{self.object}»: с этой записью связаны данные ({count}). {detail}",
            )
            return HttpResponseRedirect(self.success_url)

class ClassCreate(ObjectCreate): model = SchoolClass; form_class = SchoolClassForm; page_title = "Новый класс"; success_url = reverse_lazy("class-list")
class ClassUpdate(ObjectUpdate): model = SchoolClass; form_class = SchoolClassForm; success_url = reverse_lazy("class-list")
class ClassDelete(ObjectDelete): model = SchoolClass; success_url = reverse_lazy("class-list")
class SubjectCreate(ObjectCreate): model = Subject; form_class = SubjectForm; page_title = "Новый предмет"; success_url = reverse_lazy("subject-list")
class SubjectUpdate(ObjectUpdate): model = Subject; form_class = SubjectForm; success_url = reverse_lazy("subject-list")
class SubjectDelete(ObjectDelete): model = Subject; success_url = reverse_lazy("subject-list")

class TeacherCreate(LoginRequiredMixin, AdminRequiredMixin, FormView):
    template_name = "school/object_form.html"; form_class = TeacherForm; success_url = reverse_lazy("teacher-list")
    extra_context = {"title": "Новый учитель", "cancel_url": reverse_lazy("teacher-list")}
    def form_valid(self, form): form.save(); return super().form_valid(form)

class TeacherUpdate(TeacherCreate):
    extra_context = {"title": "Редактирование учителя", "cancel_url": reverse_lazy("teacher-list")}
    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs(); kwargs["instance"] = get_object_or_404(Teacher, pk=self.kwargs["pk"]); return kwargs

class TeacherDelete(ObjectDelete): model = Teacher; success_url = reverse_lazy("teacher-list")

class StudentCreate(LoginRequiredMixin, AdminRequiredMixin, FormView):
    template_name = "school/object_form.html"; form_class = StudentForm; success_url = reverse_lazy("student-list")
    extra_context = {"title": "Новый ученик", "cancel_url": reverse_lazy("student-list")}
    def form_valid(self, form): form.save(); return super().form_valid(form)

class StudentUpdate(StudentCreate):
    extra_context = {"title": "Редактирование ученика", "cancel_url": reverse_lazy("student-list")}
    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs(); kwargs["instance"] = get_object_or_404(Student.objects.select_related("user"), pk=self.kwargs["pk"]); return kwargs

class StudentDelete(ObjectDelete): model = Student; success_url = reverse_lazy("student-list")

class UserCreate(LoginRequiredMixin, AdminRequiredMixin, CreateView):
    model = User; form_class = UserCreateForm; template_name = "school/object_form.html"; success_url = reverse_lazy("user-list")
    extra_context = {"title": "Новый пользователь", "cancel_url": reverse_lazy("user-list")}

class UserUpdate(LoginRequiredMixin, AdminRequiredMixin, UpdateView):
    model = User; form_class = UserUpdateForm; template_name = "school/object_form.html"; success_url = reverse_lazy("user-list")
    extra_context = {"title": "Редактирование пользователя", "cancel_url": reverse_lazy("user-list")}

class UserDelete(ObjectDelete): model = User; success_url = reverse_lazy("user-list")
