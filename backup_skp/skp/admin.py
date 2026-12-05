
from django.contrib import admin
from .models import Dosen, PeriodeSKP, KegiatanDosen


# ==========================================
# ADMIN DATA DOSEN
# ==========================================

@admin.register(Dosen)
class DosenAdmin(admin.ModelAdmin):

    list_display = (
        'nama_lengkap',
        'nip',
        'nidn',
        'nuptk',
        'email',
        'kode_prodi',
        'homebase_prodi',
        'pangkat_golongan',
        'jabatan_fungsional',
        'aktif',
    )

    search_fields = (
        'nama_lengkap',
        'nip',
        'nidn',
        'nuptk',
        'email',
    )

    list_filter = (
        'aktif',
        'kode_prodi',
        'homebase_prodi',
        'pangkat_golongan',
        'jabatan_fungsional',
    )

    ordering = ('nama_lengkap',)
    list_per_page = 25


# ==========================================
# ADMIN PERIODE SKP
# ==========================================

@admin.register(PeriodeSKP)
class PeriodeSKPAdmin(admin.ModelAdmin):

    list_display = (
        'nama_periode',
        'tahun',
        'tanggal_mulai',
        'tanggal_selesai',
        'status',
    )

    search_fields = (
        'nama_periode',
        'tahun',
    )

    list_filter = (
        'tahun',
        'status',
    )

    ordering = ('-tahun', 'tanggal_mulai')
    list_per_page = 25


# ==========================================
# ADMIN KEGIATAN DOSEN
# ==========================================

@admin.register(KegiatanDosen)
class KegiatanDosenAdmin(admin.ModelAdmin):

    list_display = (
        'judul_kegiatan',
        'dosen',
        'periode',
        'kategori',
        'kelompok_hasil',
        'tanggal_kegiatan',
    )

    search_fields = (
        'judul_kegiatan',
        'uraian_kegiatan',
        'dosen__nama_lengkap',
        'dosen__nip',
        'dosen__nidn',
    )

    list_filter = (
        'kategori',
        'kelompok_hasil',
        'periode',
    )

    autocomplete_fields = (
        'dosen',
        'periode',
    )

    ordering = ('kategori', 'judul_kegiatan')
    list_per_page = 25
