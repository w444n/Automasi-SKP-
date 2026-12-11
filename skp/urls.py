from django.urls import path
from . import jad_views, views

urlpatterns = [
    path('', views.login_dosen, name='login'),
    path('ganti-password/', views.ganti_password, name='ganti_password'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('profil/', views.profil_dosen, name='profil_dosen'),
    path('profil/foto/<int:dosen_id>/', views.foto_profil_dosen, name='foto_profil_dosen'),

    # Halaman Pembuatan Dokumen (Terpadu: 6 Berkas Draft JAD + SKP, terpisah dari Pengajuan JAD)
    path('pembuatan-dokumen/', views.pembuatan_dokumen, name='pembuatan_dokumen'),

    # Modul SKP (tetap utuh & terpisah)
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
    path('arsip-dokumen/<int:arsip_id>/unduh/', views.unduh_arsip_dokumen, name='unduh_arsip_dokumen'),
    path('arsip-dokumen/<int:arsip_id>/hapus/', views.hapus_arsip_dokumen, name='hapus_arsip_dokumen'),
    path('dokumen/<int:dokumen_id>/unduh/', views.unduh_dokumen, name='unduh_dokumen'),

    # Modul Jabatan Akademik Dosen (JAD — Lektor ke Atas, Ekosistem Asisten Ahli, & Visualisasi)
    path('jad/', jad_views.jad_list, name='jad_list'),
    path('jad/buat/', jad_views.jad_create_or_edit, name='jad_create'),
    path('jad/<int:pengajuan_id>/', jad_views.jad_detail, name='jad_detail'),
    path('jad/<int:pengajuan_id>/edit/', jad_views.jad_create_or_edit, name='jad_edit'),
    path('jad/<int:pengajuan_id>/dokumen-aa/', jad_views.jad_upload_dokumen_aa, name='jad_upload_dokumen_aa'),
    path('jad/<int:pengajuan_id>/ajukan-aa/', jad_views.jad_submit_aa, name='jad_submit_aa'),
    path('jad/<int:pengajuan_id>/hapus/', jad_views.jad_delete, name='jad_delete'),
    path('jad/<int:pengajuan_id>/generate/<str:jenis_dokumen>/', jad_views.jad_generate_doc, name='jad_generate_doc'),
    path('jad/<int:pengajuan_id>/bundle/<str:paket>/', jad_views.jad_generate_bundle, name='jad_generate_bundle'),
    path('jad/<int:pengajuan_id>/sk-aa-pdf/', jad_views.jad_unduh_sk_aa_pdf, name='jad_unduh_sk_aa_pdf'),
    path('jad/arsip/<int:dokumen_id>/unduh/', jad_views.jad_unduh_arsip, name='jad_unduh_arsip'),
    path('jad/panel-aa/', jad_views.jad_panel_aa, name='jad_panel_aa'),
    path('jad/panel-aa/<int:pengajuan_id>/', jad_views.jad_nilai_aa, name='jad_nilai_aa'),
    path('jad/visualisasi/', jad_views.jad_visualisasi, name='jad_visualisasi'),

    # Notifikasi & autentikasi
    path('notifikasi/<int:notif_id>/baca/', views.baca_notifikasi, name='baca_notifikasi'),
    path('notifikasi/baca-semua/', views.baca_semua_notifikasi, name='baca_semua_notifikasi'),
    path('notifikasi/<int:notif_id>/hapus/', views.hapus_notifikasi, name='hapus_notifikasi'),
    path('notifikasi/hapus-semua/', views.hapus_semua_notifikasi, name='hapus_semua_notifikasi'),
    path('notifikasi/tutup-peringatan-pw/', views.tutup_peringatan_password, name='tutup_peringatan_password'),
    path('aset/bg-kampus.jpg', views.bg_kampus_image, name='bg_kampus_image'),
    path('aset/logo-icon.png', views.logo_icon_png, name='logo_icon_png'),
    path('favicon.ico', views.favicon_ico, name='favicon_ico'),
    path('leave-impersonate/', views.leave_impersonate, name='leave_impersonate'),
    path('logout/', views.logout_dosen, name='logout'),
]
