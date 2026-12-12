from django.urls import path

from .views.csrf import CSRFTokenView
from .views.login import LoginView
from .views.logout import LogoutView
from .views.me import CurrentUserView
from .views.password import ChangePasswordView
from .views.refresh import RefreshTokenView
from .views.users import UserDetailView, UserListCreateView


app_name = "accounts"


urlpatterns = [
    path(
        "csrf/",
        CSRFTokenView.as_view(),
        name="csrf",
    ),
    path(
        "login/",
        LoginView.as_view(),
        name="login",
    ),
    path(
        "logout/",
        LogoutView.as_view(),
        name="logout",
    ),
    path(
        "refresh/",
        RefreshTokenView.as_view(),
        name="refresh",
    ),
    path(
        "me/",
        CurrentUserView.as_view(),
        name="me",
    ),
    path(
        "change-password/",
        ChangePasswordView.as_view(),
        name="change-password",
    ),
    path(
        "users/",
        UserListCreateView.as_view(),
        name="user-list-create",
    ),
    path(
        "users/<uuid:uuid>/",
        UserDetailView.as_view(),
        name="user-detail",
    ),
]
