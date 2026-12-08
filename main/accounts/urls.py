from django.urls import path
from .views import ProfileView, StudentAccountSettingsView

urlpatterns = [
    path("profile/", ProfileView.as_view(), name="profile"),
    path("account/settings/", StudentAccountSettingsView.as_view(), name="student-account-settings"),
]
