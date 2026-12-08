"""Create a repeatable school dataset for local UI previews."""
from datetime import date, time

from django.core.management.base import BaseCommand
from django.db import transaction
from django.contrib.auth.hashers import make_password

from accounts.models import User
from journal.models import Attendance, Grade
from schedule.models import Lesson
from school.models import SchoolClass, Student, Subject, Teacher


DEMO_PASSWORD = "DemoEduPage2026!"
DEMO_PASSWORD_HASH = None
FIRST_NAMES = (
    "Айжан", "Нурбек", "Мээрим", "Тимур", "Алина", "Эмир", "Арууке", "Данияр",
    "Жанна", "Ильяс", "Камила", "Марат", "Нурайым", "Руслан", "Сабина", "Эрмек",
    "Аделина", "Бекзат", "Диана", "Самат",
)
LAST_NAMES = (
    "Абдраева", "Асанов", "Бекова", "Жумаев", "Ибраимова", "Кадыров", "Осмонова",
    "Токтосунов", "Садыкова", "Иманов", "Мамбетова", "Турсунов", "Эсенова",
    "Байзаков", "Калиева",
)
TEACHER_NAMES = (
    ("Анна", "Садыкова"), ("Бакыт", "Иманов"), ("Гульмира", "Токтосунова"),
    ("Нурсултан", "Мамбетова"), ("Эльвира", "Осмонова"), ("Руслан", "Байзаков"),
    ("Айгуль", "Калиева"), ("Марат", "Эсенов"), ("Динара", "Турсунова"),
    ("Самат", "Абдраев"), ("Жылдыз", "Бекова"), ("Таалай", "Жумаев"),
)


def ensure_user(username, first_name, last_name, role):
    global DEMO_PASSWORD_HASH
    user, created = User.objects.get_or_create(
        username=username,
        defaults={"first_name": first_name, "last_name": last_name, "role": role},
    )
    if created:
        # These preview-only accounts all use the same documented demo password.
        # Hash it once to keep a 300-student seed fast while still storing a Django hash.
        if DEMO_PASSWORD_HASH is None:
            DEMO_PASSWORD_HASH = make_password(DEMO_PASSWORD)
        user.password = DEMO_PASSWORD_HASH
        user.save(update_fields=["password"])
    return user


def demo_student_username(index):
    return "demo_student" if index == 0 else f"demo_student_{index + 1}"


class Command(BaseCommand):
    help = "Создать демонстрационные классы, аккаунты, оценки, посещаемость и расписание."

    @transaction.atomic
    def handle(self, *args, **options):
        ensure_user("demo_admin", "Демо", "Администратор", User.Role.ADMIN)

        teachers = []
        for index, (first_name, last_name) in enumerate(TEACHER_NAMES):
            username = "demo_teacher" if index == 0 else f"demo_teacher_{index + 1}"
            user = ensure_user(username, first_name, last_name, User.Role.TEACHER)
            teacher, _ = Teacher.objects.get_or_create(user=user)
            teachers.append(teacher)

        subjects = [
            Subject.objects.get_or_create(name=name)[0]
            for name in (
                "Математика · демо", "Русский язык · демо", "История · демо",
                "Информатика · демо", "Биология · демо",
            )
        ]
        class_names = [
            f"Демо {grade}{letter}"
            for grade in range(7, 12)
            for letter in ("А", "Б", "С")
        ]
        classes = [SchoolClass.objects.get_or_create(name=name)[0] for name in class_names]

        for teacher_index, teacher in enumerate(teachers):
            teacher.subjects.set(subjects)
            teacher.school_classes.set(classes[teacher_index::len(teachers)])
        for class_index, school_class in enumerate(classes):
            school_class.homeroom_teacher = teachers[class_index % len(teachers)]
            school_class.save(update_fields=["homeroom_teacher"])

        students = []
        for class_index, school_class in enumerate(classes):
            for class_student_index in range(20):
                index = class_index * 20 + class_student_index
                first_name = FIRST_NAMES[index % len(FIRST_NAMES)]
                last_name = LAST_NAMES[index // len(FIRST_NAMES)]
                user = ensure_user(
                    demo_student_username(index), first_name, last_name, User.Role.STUDENT
                )
                student, _ = Student.objects.get_or_create(
                    user=user,
                    defaults={"school_class": school_class},
                )
                if student.school_class_id != school_class.pk:
                    student.school_class = school_class
                    student.save(update_fields=["school_class"])
                students.append(student)

        # Two sample periods per weekday. Three teachers with a second class teach it later.
        early_periods = ((time(8, 30), time(9, 15)), (time(9, 30), time(10, 15)))
        late_periods = ((time(12, 30), time(13, 15)), (time(13, 30), time(14, 15)))
        for class_index, school_class in enumerate(classes):
            teacher = teachers[class_index % len(teachers)]
            periods = late_periods if class_index >= len(teachers) else early_periods
            for weekday in range(5):
                for period_index, (start, end) in enumerate(periods):
                    subject = subjects[(weekday + period_index + class_index) % len(subjects)]
                    Lesson.objects.update_or_create(
                        school_class=school_class,
                        weekday=weekday,
                        time_start=start,
                        defaults={"time_end": end, "subject": subject, "teacher": teacher},
                    )

        sample_date = date(2026, 12, 1)
        for index, student in enumerate(students):
            class_teacher = teachers[index // 20 % len(teachers)]
            for subject_index, subject in enumerate(subjects[:3]):
                Grade.objects.update_or_create(
                    student=student,
                    subject=subject,
                    date=sample_date,
                    grade_type=Grade.GradeType.CURRENT,
                    defaults={
                        "teacher": class_teacher,
                        "value": 2 + ((index + subject_index) % 4),
                        "comment": "Демонстрационная оценка",
                    },
                )
                Attendance.objects.get_or_create(
                    student=student,
                    subject=subject,
                    lesson_date=sample_date,
                    defaults={
                        "status": (
                            Attendance.Status.ABSENT
                            if (index + subject_index) % 5 == 0
                            else Attendance.Status.PRESENT
                        )
                    },
                )

        self.stdout.write(self.style.SUCCESS(
            "Демо-данные готовы: 15 классов (7–11 А/Б/С), 300 учеников, "
            "5 предметов, 12 учителей, 150 уроков и записи журнала. "
            f"Вход demo_admin / demo_teacher / demo_student; пароль: {DEMO_PASSWORD}"
        ))
