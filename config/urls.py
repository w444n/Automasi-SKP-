from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from skp import jad_views, views

urlpatterns = [
    # Rute JAD, Login As & Notifikasi khusus konteks Admin (menggunakan sesi cookie /admin yang terpisah)
    path('admin/login-as/<int:dosen_id>/', views.admin_login_as_dosen, name='admin_login_as_dosen'),
    path('admin/notifikasi/<int:notif_id>/baca/', views.baca_notifikasi, name='admin_baca_notifikasi'),
    path('admin/notifikasi/baca-semua/', views.baca_semua_notifikasi, name='admin_baca_semua_notifikasi'),
    path('admin/notifikasi/<int:notif_id>/hapus/', views.hapus_notifikasi, name='admin_hapus_notifikasi'),
    path('admin/notifikasi/hapus-semua/', views.hapus_semua_notifikasi, name='admin_hapus_semua_notifikasi'),
    path('admin/arsip-dokumen/<int:arsip_id>/unduh/', views.unduh_arsip_dokumen, name='admin_unduh_arsip_dokumen'),
    path('admin/jad/visualisasi/', jad_views.jad_visualisasi, name='admin_jad_visualisasi'),
    path('admin/jad/panel-aa/', jad_views.jad_panel_aa, name='admin_jad_panel_aa'),
    path('admin/jad/buat/', jad_views.jad_create_or_edit, name='admin_jad_create'),
    path('admin/jad/<int:pengajuan_id>/', jad_views.jad_detail, name='admin_jad_detail'),
    path('admin/jad/<int:pengajuan_id>/edit/', jad_views.jad_create_or_edit, name='admin_jad_edit'),
    path('admin/jad/<int:pengajuan_id>/dokumen-aa/', jad_views.jad_upload_dokumen_aa, name='admin_jad_upload_dokumen_aa'),
    path('admin/jad/<int:pengajuan_id>/ajukan-aa/', jad_views.jad_submit_aa, name='admin_jad_submit_aa'),
    path('admin/jad/<int:pengajuan_id>/hapus/', jad_views.jad_delete, name='admin_jad_delete'),
    path('admin/jad/<int:pengajuan_id>/nilai-aa/', jad_views.jad_nilai_aa, name='admin_jad_nilai_aa'),
    path('admin/jad/<int:pengajuan_id>/generate/<str:jenis_dokumen>/', jad_views.jad_generate_doc, name='admin_jad_generate_doc'),
    path('admin/jad/<int:pengajuan_id>/bundle/<str:paket>/', jad_views.jad_generate_bundle, name='admin_jad_generate_bundle'),
    path('admin/jad/<int:pengajuan_id>/sk-aa-pdf/', jad_views.jad_unduh_sk_aa_pdf, name='admin_jad_unduh_sk_aa_pdf'),
    path('admin/jad/arsip/<int:dokumen_id>/unduh/', jad_views.jad_unduh_arsip, name='admin_jad_unduh_arsip'),

    path('admin/', admin.site.urls),
    path('', include('skp.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
