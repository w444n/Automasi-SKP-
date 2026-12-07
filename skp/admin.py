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
        'identitas_ringkas',
        'homebase_prodi',
        'jabatan_fungsional',
        'tmt',
        'aktif',
    )
    list_select_related = ('user',)
    search_fields = (
        'nama_lengkap',
        'nip',
        'nidn',
        'nuptk',
        'email',
    )
    list_filter = (
        'aktif',
        'homebase_prodi',
        'jabatan_fungsional',
    )
    fieldsets = (
        ('Identitas Dosen', {
            'fields': ('nama_lengkap', 'nip', 'nidn', 'nuptk', 'email'),
        }),
        ('Kepegawaian & Program Studi', {
            'fields': (
                'kode_prodi',
                'homebase_prodi',
                'pangkat_golongan',
                'jabatan_fungsional',
                'tmt',
                'tmt_terverifikasi',
            ),
        }),
        ('Pengaturan Akun', {
            'fields': ('user', 'aktif', 'wajib_ganti_password'),
        }),
    )
    ordering = ('nama_lengkap',)
    list_per_page = 25
    show_full_result_count = False

    @admin.display(description='NIP / NIDN / NUPTK')
    def identitas_ringkas(self, obj):
        return obj.nidn or obj.nuptk or obj.nip or '-'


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
    list_editable = ('status',)
    list_select_related = ('dosen',)
    search_fields = (
        'nama_periode',
        'tahun',
        'dosen__nama_lengkap',
        'dosen__nip',
        'dosen__nidn',
    )
    list_filter = (
        'status',
        'tahun',
    )
    fieldsets = (
        ('Informasi Periode', {
            'fields': ('dosen', 'nama_periode', 'tahun'),
        }),
        ('Jadwal & Status', {
            'fields': ('tanggal_mulai', 'tanggal_selesai', 'status'),
        }),
    )
    autocomplete_fields = ('dosen',)
    ordering = ('-tahun', 'tanggal_mulai')
    list_per_page = 25
    show_full_result_count = False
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
        'judul_ringkas',
        'dosen',
        'periode',
        'kategori',
        'kelompok_hasil',
    )
    list_select_related = ('dosen', 'periode')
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
    fieldsets = (
        ('Informasi Utama', {
            'fields': ('dosen', 'periode', 'kategori', 'kelompok_hasil', 'judul_kegiatan'),
        }),
        ('Pengajaran (Periode Genap & Ganjil)', {
            'fields': ('periode_genap', 'uraian_genap', 'periode_ganjil', 'uraian_ganjil'),
        }),
        ('Penelitian', {
            'fields': ('judul_jurnal', 'indeks_jurnal', 'tautan_bukti'),
        }),
        ('Pengabdian & Penunjang', {
            'fields': ('uraian_kegiatan', 'tahun_kegiatan', 'profesi_peran', 'nomor_sk'),
        }),
        ('Data Tambahan / Riwayat Lama', {
            'classes': ('collapse',),
            'fields': (
                'indikator_target',
                'realisasi',
                'bukti_dukung',
                'file_bukti_dukung',
                'tanggal_kegiatan',
                'detail_tambahan',
            ),
        }),
    )
    autocomplete_fields = (
        'dosen',
        'periode',
    )
    ordering = ('kategori', 'judul_kegiatan')
    list_per_page = 25
    show_full_result_count = False

    @admin.display(description='Judul / Kegiatan')
    def judul_ringkas(self, obj):
        return obj.ringkasan_judul


@admin.register(PejabatPenilaiSKP)
class PejabatPenilaiSKPAdmin(admin.ModelAdmin):
    list_display = (
        'nama_lengkap',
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
    fieldsets = (
        ('Identitas Pejabat Penilai', {
            'fields': ('nama_lengkap', 'nip', 'nidn'),
        }),
        ('Jabatan & Status', {
            'fields': ('pangkat_golongan', 'jabatan', 'unit_kerja', 'aktif', 'diperbarui_pada'),
        }),
    )
    readonly_fields = ('diperbarui_pada',)
    ordering = ('-aktif', 'nama_lengkap')
    actions = ('jadikan_aktif',)

    @admin.action(description='Aktifkan pejabat penilai terpilih (1 pejabat)')
    def jadikan_aktif(self, request, queryset):
        pejabat = queryset.first()
        if pejabat:
            pejabat.aktif = True
            pejabat.save()
            self.message_user(
                request,
                f'{pejabat.nama_lengkap} ditetapkan sebagai Pejabat Penilai aktif.',
            )


@admin.register(DokumenSKP)
class DokumenSKPAdmin(admin.ModelAdmin):
    list_display = (
        'nama_file',
        'dosen',
        'periode',
        'dibuat_pada',
    )
    list_select_related = ('dosen', 'periode')
    search_fields = (
        'nama_file',
        'dosen__nama_lengkap',
        'dosen__nip',
        'dosen__nidn',
        'periode__nama_periode',
    )
    list_filter = ('periode__tahun',)
    autocomplete_fields = ('dosen', 'periode')
    readonly_fields = ('dibuat_pada',)
    ordering = ('-dibuat_pada',)
    list_per_page = 25
    show_full_result_count = False
