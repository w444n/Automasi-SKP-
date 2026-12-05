
from django.urls import path
from . import views

urlpatterns = [
    path("", views.login_dosen, name="login"),
    path("ganti-password/", views.ganti_password, name="ganti_password"),

    path("dashboard/", views.dashboard, name="dashboard"),
    path("profil/", views.profil_dosen, name="profil_dosen"),
    path("periode/", views.periode_skp, name="periode_skp"),

    path("logout/", views.logout_dosen, name="logout"),
]
