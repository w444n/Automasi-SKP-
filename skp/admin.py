from django.contrib import admin
from .models import (
    Dosen,
    PeriodeSKP,
    KegiatanDosen,
    PejabatPenilaiSKP,
    DokumenSKP,
)

admin.site.site_header = 'SKP Dosen Universitas Nusa Putra (Admin)'
admin.site.site_title = 'SKP Dosen Universitas Nusa Putra (Admin)'
admin.site.index_title = 'SKP Dosen Universitas Nusa Putra (Admin)'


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
        'tmt',
        'wajib_ganti_password',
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
        'wajib_ganti_password',
        'kode_prodi',
        'homebase_prodi',
        'pangkat_golongan',
        'jabatan_fungsional',
    )
    ordering = ('nama_lengkap',)
    list_per_page = 25


@admin.register(PeriodeSKP)
class PeriodeSKPAdmin(admin.ModelAdmin):
    list_display = (
        'nama_periode',
        'dosen',
        'tahun',
        'tanggal_mulai',
        'tanggal_selesai',
        'status',
    )
    search_fields = (
        'nama_periode',
        'tahun',
        'dosen__nama_lengkap',
        'dosen__nip',
        'dosen__nidn',
    )
    list_filter = (
        'tahun',
        'status',
    )
    autocomplete_fields = ('dosen',)
    ordering = ('-tahun', 'tanggal_mulai')
    list_per_page = 25
    actions = ('buka_periode', 'tutup_periode', 'jadikan_draft_periode')

    @admin.action(description='Ubah status periode terpilih menjadi Dibuka')
    def buka_periode(self, request, queryset):
        updated = queryset.update(status='DIBUKA')
        self.message_user(request, f'{updated} periode SKP berhasil dibuka.')

    @admin.action(description='Ubah status periode terpilih menjadi Ditutup')
    def tutup_periode(self, request, queryset):
        updated = queryset.update(status='DITUTUP')
        self.message_user(request, f'{updated} periode SKP berhasil ditutup.')

    @admin.action(description='Ubah status periode terpilih menjadi Draft')
    def jadikan_draft_periode(self, request, queryset):
        updated = queryset.update(status='DRAFT')
        self.message_user(request, f'{updated} periode SKP berhasil diubah menjadi Draft.')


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
        'periode_genap',
        'periode_ganjil',
        'judul_jurnal',
        'indeks_jurnal',
        'nomor_sk',
        'profesi_peran',
        'dosen__nama_lengkap',
        'dosen__nip',
        'dosen__nidn',
        'dosen__nuptk',
    )
    list_filter = (
        'kategori',
        'kelompok_hasil',
        'periode__tahun',
    )
    autocomplete_fields = (
        'dosen',
        'periode',
    )
    ordering = ('kategori', 'judul_kegiatan')
    list_per_page = 25


@admin.register(PejabatPenilaiSKP)
class PejabatPenilaiSKPAdmin(admin.ModelAdmin):
    list_display = (
        'nama_lengkap',
        'nip',
        'nidn',
        'pangkat_golongan',
        'jabatan',
        'unit_kerja',
        'aktif',
        'diperbarui_pada',
    )
    search_fields = (
        'nama_lengkap',
        'nip',
        'nidn',
        'jabatan',
        'unit_kerja',
    )
    list_filter = ('aktif',)
    readonly_fields = ('diperbarui_pada',)
    ordering = ('-aktif', 'nama_lengkap')


@admin.register(DokumenSKP)
class DokumenSKPAdmin(admin.ModelAdmin):
    list_display = (
        'nama_file',
        'dosen',
        'periode',
        'dibuat_pada',
    )
    search_fields = (
        'nama_file',
        'dosen__nama_lengkap',
        'dosen__nip',
        'dosen__nidn',
        'periode__nama_periode',
    )
    list_filter = ('periode__tahun', 'dibuat_pada')
    autocomplete_fields = ('dosen', 'periode')
    readonly_fields = ('dibuat_pada',)
    ordering = ('-dibuat_pada',)
    list_per_page = 25
