from django.urls import path
from . import views

urlpatterns = [
    path('', views.login_dosen, name='login'),
    path('ganti-password/', views.ganti_password, name='ganti_password'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('profil/', views.profil_dosen, name='profil_dosen'),
    path('periode/', views.periode_skp, name='periode_skp'),
    path(
        'periode/<int:periode_id>/kegiatan/<str:kategori>/',
        views.daftar_kegiatan,
        name='daftar_kegiatan',
    ),
    path(
        'kegiatan/<int:kegiatan_id>/edit/',
        views.edit_kegiatan,
        name='edit_kegiatan',
    ),
    path(
        'kegiatan/<int:kegiatan_id>/hapus/',
        views.hapus_kegiatan,
        name='hapus_kegiatan',
    ),
    path('periode/<int:periode_id>/rekap/', views.rekap_skp, name='rekap_skp'),
    path('periode/<int:periode_id>/generate/', views.generate_skp, name='generate_skp'),
    path('riwayat-dokumen/', views.riwayat_dokumen, name='riwayat_dokumen'),
    path('dokumen/<int:dokumen_id>/unduh/', views.unduh_dokumen, name='unduh_dokumen'),
    path('aset/bg-kampus.jpg', views.bg_kampus_image, name='bg_kampus_image'),
    path('aset/logo-icon.png', views.logo_icon_png, name='logo_icon_png'),
    path('favicon.ico', views.favicon_ico, name='favicon_ico'),
    path('logout/', views.logout_dosen, name='logout'),
]
