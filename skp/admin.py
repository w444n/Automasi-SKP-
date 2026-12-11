from django import forms
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.db import models
from django.utils.html import format_html

from .models import (
    ArsipDokumenDosen,
    Berita,
    Dosen,
    PeriodeSKP,
    KegiatanDosen,
    Notifikasi,
    PejabatPenilaiSKP,
    DokumenSKP,
    PengajuanJAD,
    DokumenJAD,
)
from .notifications import kirim_notifikasi

User = get_user_model()

admin.site.site_header = 'Jabatan Akademik Dosen Universitas Nusa Putra (Admin)'
admin.site.site_title = 'Jabatan Akademik Dosen Universitas Nusa Putra (Admin)'
admin.site.index_title = 'Jabatan Akademik Dosen Universitas Nusa Putra (Admin)'

DATE_INPUT_OVERRIDES = {
    models.DateField: {
        'widget': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
    },
}


def _render_status_badge(is_active, label_true='Aktif', label_false='Nonaktif'):
    if is_active:
        return format_html('<span class="skp-badge skp-badge-success">{}</span>', label_true)
    return format_html('<span class="skp-badge skp-badge-muted">{}</span>', label_false)


class DosenAdminForm(forms.ModelForm):
    jabatan_fungsional = forms.ChoiceField(
        label='Jabatan Akademik / Fungsional',
        choices=Dosen.JABATAN_CHOICES,
        required=False,
    )

    class Meta:
        model = Dosen
        fields = '__all__'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.initial['jabatan_fungsional'] = self.instance.jabatan_normalisasi
        else:
            self.initial['jabatan_fungsional'] = 'Tenaga Pengajar'

    def clean_jabatan_fungsional(self):
        return Dosen.normalisasi_jabatan(self.cleaned_data.get('jabatan_fungsional'))


@admin.register(Dosen)
class DosenAdmin(admin.ModelAdmin):
    form = DosenAdminForm
    formfield_overrides = DATE_INPUT_OVERRIDES
    list_display = (
        'nama_lengkap',
        'identitas_ringkas',
        'homebase_prodi',
        'jabatan_fungsional',
        'tmt_jabatan_fungsional',
        'pengingat_jad_badge',
        'status_aktif_badge',
    )
    search_fields = (
        'nama_lengkap',
        'nip',
        'nidn',
        'nuptk',
        'email',
        'homebase_prodi',
        'jabatan_fungsional',
    )
    list_filter = ()
    fieldsets = (
        ('Identitas Dosen', {
            'fields': (
                'foto_profil',
                'nama_lengkap',
                'nip',
                'nidn',
                'nuptk',
                'email',
                'jenis_kelamin',
                'tempat_lahir',
                'tanggal_lahir',
                'status_dosen_tetap',
            ),
        }),
        ('Jabatan Akademik & TMT JAD (Terpisah dari TMT SKP)', {
            'fields': (
                'jabatan_fungsional',
                'tmt_jabatan_fungsional',
                'pangkat_golongan',
                'tmt_pangkat_golongan',
                'pendidikan_tertinggi',
                'tahun_lulus_tertinggi',
                'bidang_ilmu',
                'fakultas',
                'homebase_prodi',
            ),
        }),
        ('Data SKP (Modul SKP)', {
            'fields': (
                'kode_prodi',
                'tmt',
                'tmt_terverifikasi',
            ),
        }),
        ('Pengaturan Akun & Akses Tim Penilai AA', {
            'fields': ('user', 'is_tim_penilai_aa', 'aktif', 'wajib_ganti_password'),
        }),
    )
    ordering = ('nama_lengkap',)
    list_per_page = 25
    show_full_result_count = False

    @admin.display(description='NIP / NIDN / NUPTK')
    def identitas_ringkas(self, obj):
        return obj.nidn or obj.nuptk or obj.nip or '-'

    @admin.display(description='Pengingat 2 Thn JAD')
    def pengingat_jad_badge(self, obj):
        info = obj.info_kenaikan_jad
        kode = info['status_kode']
        if kode == 'MEMENUHI':
            return format_html('<span class="skp-badge skp-badge-success">{}</span>', 'Siap Naik (≥2 Thn)')
        if kode == 'MENDEKATI':
            return format_html('<span class="skp-badge skp-badge-maroon">{}</span>', 'Mendekati 2 Thn')
        if kode == 'TERTINGGI':
            return format_html('<span class="skp-badge skp-badge-maroon">{}</span>', 'Profesor/Guru Besar')
        if kode == 'BELUM_ADA_TMT':
            return format_html('<span class="skp-badge skp-badge-muted">{}</span>', 'TMT Kosong')
        return format_html('<span class="skp-badge skp-badge-muted">{}</span>', info['target_tanggal'].strftime('%d %b %Y'))

    @admin.display(description='Status', ordering='aktif')
    def status_aktif_badge(self, obj):
        return _render_status_badge(obj.aktif)


@admin.register(PeriodeSKP)
class PeriodeSKPAdmin(admin.ModelAdmin):
    formfield_overrides = DATE_INPUT_OVERRIDES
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
    list_filter = ()
    fieldsets = (
        ('Informasi Periode', {
            'fields': ('dosen', 'nama_periode', 'tahun'),
        }),
        ('Jadwal & Status (Custom per Dosen)', {
            'fields': ('tanggal_mulai', 'tanggal_selesai', 'status'),
        }),
    )
    ordering = ('-tahun', 'tanggal_mulai')
    list_per_page = 25
    show_full_result_count = False
    actions = ('buka_periode', 'tutup_periode', 'jadikan_draft_periode')

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'dosen':
            kwargs['queryset'] = Dosen.objects.only(
                'id', 'nama_lengkap', 'nidn', 'nuptk', 'nip'
            ).order_by('nama_lengkap')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def save_model(self, request, obj, form, change):
        old_status = None
        if change and obj.pk:
            old_status = (
                PeriodeSKP.objects.filter(pk=obj.pk)
                .values_list('status', flat=True)
                .first()
            )
        super().save_model(request, obj, form, change)
        if obj.status == 'DIBUKA' and old_status != 'DIBUKA' and obj.dosen and obj.dosen.user_id:
            kirim_notifikasi(
                obj.dosen.user,
                kategori='SKP_PERIODE',
                judul=f'Periode SKP Dibuka: {obj.nama_periode}',
                pesan=(
                    f'Admin telah membuka periode {obj.nama_periode} '
                    f'({obj.tanggal_mulai:%d %b %Y} – {obj.tanggal_selesai:%d %b %Y}). '
                    'Silakan lengkapi kegiatan SKP Anda.'
                ),
                tautan='/periode/',
            )

    @admin.action(description='Ubah status periode terpilih menjadi Dibuka')
    def buka_periode(self, request, queryset):
        to_notify = list(
            queryset.exclude(status='DIBUKA')
            .select_related('dosen__user')
            .only('id', 'nama_periode', 'tanggal_mulai', 'tanggal_selesai', 'dosen__user_id')
        )
        updated = queryset.update(status='DIBUKA')
        for p in to_notify:
            if p.dosen and p.dosen.user_id:
                kirim_notifikasi(
                    p.dosen.user,
                    kategori='SKP_PERIODE',
                    judul=f'Periode SKP Dibuka: {p.nama_periode}',
                    pesan=(
                        f'Admin telah membuka periode {p.nama_periode} '
                        f'({p.tanggal_mulai:%d %b %Y} – {p.tanggal_selesai:%d %b %Y}). '
                        'Silakan lengkapi kegiatan SKP Anda.'
                    ),
                    tautan='/periode/',
                )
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
    formfield_overrides = DATE_INPUT_OVERRIDES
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
    list_filter = ()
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
    ordering = ('kategori', 'judul_kegiatan')
    list_per_page = 25
    show_full_result_count = False

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'dosen':
            kwargs['queryset'] = Dosen.objects.only(
                'id', 'nama_lengkap', 'nidn', 'nuptk', 'nip'
            ).order_by('nama_lengkap')
        elif db_field.name == 'periode':
            kwargs['queryset'] = PeriodeSKP.objects.only(
                'id', 'nama_periode', 'tahun', 'dosen_id'
            ).order_by('-tahun', 'nama_periode')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    @admin.display(description='Judul / Kegiatan')
    def judul_ringkas(self, obj):
        return obj.ringkasan_judul


@admin.register(PejabatPenilaiSKP)
class PejabatPenilaiSKPAdmin(admin.ModelAdmin):
    list_display = (
        'nama_lengkap',
        'jabatan',
        'unit_kerja',
        'status_aktif_badge',
        'diperbarui_pada',
    )
    search_fields = (
        'nama_lengkap',
        'nip',
        'nidn',
        'jabatan',
        'unit_kerja',
    )
    list_filter = ()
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
    show_full_result_count = False
    actions = ('jadikan_aktif',)

    @admin.display(description='Status', ordering='aktif')
    def status_aktif_badge(self, obj):
        return _render_status_badge(obj.aktif)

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
    list_filter = ()
    readonly_fields = ('dibuat_pada',)
    ordering = ('-dibuat_pada',)
    list_per_page = 25
    show_full_result_count = False

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'dosen':
            kwargs['queryset'] = Dosen.objects.only(
                'id', 'nama_lengkap', 'nidn', 'nuptk', 'nip'
            ).order_by('nama_lengkap')
        elif db_field.name == 'periode':
            kwargs['queryset'] = PeriodeSKP.objects.only(
                'id', 'nama_periode', 'tahun', 'dosen_id'
            ).order_by('-tahun', 'nama_periode')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(PengajuanJAD)
class PengajuanJADAdmin(admin.ModelAdmin):
    formfield_overrides = DATE_INPUT_OVERRIDES
    list_display = (
        'dosen',
        'jalur',
        'jabatan_asal',
        'jabatan_tujuan',
        'bidang_ilmu',
        'status',
        'updated_at',
    )
    list_select_related = ('dosen',)
    search_fields = (
        'dosen__nama_lengkap',
        'dosen__nidn',
        'dosen__nuptk',
        'bidang_ilmu',
        'jabatan_tujuan',
    )
    list_filter = ()
    ordering = ('-updated_at',)
    list_per_page = 25
    show_full_result_count = False


@admin.register(DokumenJAD)
class DokumenJADAdmin(admin.ModelAdmin):
    list_display = (
        'nama_file',
        'dosen',
        'jenis_dokumen',
        'dibuat_pada',
    )
    list_select_related = ('dosen', 'pengajuan')
    search_fields = (
        'nama_file',
        'dosen__nama_lengkap',
        'dosen__nidn',
        'dosen__nuptk',
    )
    list_filter = ()
    readonly_fields = ('dibuat_pada',)
    ordering = ('-dibuat_pada',)
    list_per_page = 25
    show_full_result_count = False


@admin.register(ArsipDokumenDosen)
class ArsipDokumenDosenAdmin(admin.ModelAdmin):
    list_display = (
        'judul',
        'dosen',
        'kategori_badge',
        'nomor_dokumen',
        'tahun',
        'diunggah_pada',
        'tombol_unduh',
    )
    list_select_related = ('dosen',)
    search_fields = (
        'judul',
        'nomor_dokumen',
        'tahun',
        'nama_file',
        'dosen__nama_lengkap',
        'dosen__nidn',
        'dosen__nuptk',
        'dosen__nip',
    )
    list_filter = ()
    fieldsets = (
        ('Arsip Dokumen Dosen (SK Jabatan Fungsional / Ijazah / Serdos / Lainnya)', {
            'fields': (
                'dosen',
                'kategori',
                'judul',
                'nomor_dokumen',
                'tahun',
                'file_dokumen',
            ),
        }),
    )
    ordering = ('-diunggah_pada',)
    list_per_page = 25
    show_full_result_count = False

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'dosen':
            kwargs['queryset'] = Dosen.objects.only(
                'id', 'nama_lengkap', 'nidn', 'nuptk', 'nip'
            ).order_by('nama_lengkap')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def save_model(self, request, obj, form, change):
        import os
        if not change or not obj.diunggah_oleh_id:
            obj.diunggah_oleh = request.user
        if 'file_dokumen' in form.changed_data and obj.file_dokumen:
            obj.nama_file = os.path.basename(obj.file_dokumen.name)[:255]
        super().save_model(request, obj, form, change)

    @admin.display(description='Kategori', ordering='kategori')
    def kategori_badge(self, obj):
        if obj.kategori == 'SK_JAFUNG':
            return format_html('<span class="skp-badge skp-badge-maroon">{}</span>', 'SK Jabatan Fungsional')
        if obj.kategori == 'IJAZAH':
            return format_html('<span class="skp-badge skp-badge-muted">{}</span>', 'Ijazah Dosen')
        if obj.kategori == 'SERDOS':
            return format_html('<span class="skp-badge skp-badge-success">{}</span>', 'Sertifikasi Dosen (Serdos)')
        return format_html('<span class="skp-badge skp-badge-muted">{}</span>', 'Lainnya')

    @admin.display(description='File')
    def tombol_unduh(self, obj):
        if not obj.file_dokumen:
            return '-'
        return format_html(
            '<a class="button" href="/admin/arsip-dokumen/{}/unduh/" download style="padding:4px 10px;font-size:0.78rem;">Unduh</a>',
            obj.pk,
        )


@admin.register(Berita)
class BeritaAdmin(admin.ModelAdmin):
    list_display = (
        'judul',
        'status_tampil_badge',
        'disematkan_badge',
        'dibuat_oleh',
        'dibuat_pada',
    )
    list_select_related = ('dibuat_oleh',)
    search_fields = ('judul', 'isi')
    list_filter = ()
    fieldsets = (
        ('Konten Berita untuk Seluruh Dosen', {
            'fields': ('judul', 'isi', 'tautan', 'disematkan', 'aktif'),
        }),
    )
    ordering = ('-disematkan', '-dibuat_pada')
    list_per_page = 25
    show_full_result_count = False

    def save_model(self, request, obj, form, change):
        if not change or not obj.dibuat_oleh_id:
            obj.dibuat_oleh = request.user
        super().save_model(request, obj, form, change)

    @admin.display(description='Tampil', ordering='aktif')
    def status_tampil_badge(self, obj):
        return _render_status_badge(obj.aktif, 'Aktif', 'Disembunyikan')

    @admin.display(description='Prioritas', ordering='disematkan')
    def disematkan_badge(self, obj):
        if obj.disematkan:
            return format_html('<span class="skp-badge skp-badge-maroon">{}</span>', 'Penting')
        return format_html('<span class="skp-badge skp-badge-muted">{}</span>', 'Normal')


# Ganti UserAdmin bawaan agar kolom boolean tidak menampilkan ikon <img> yang pecah di Vercel
try:
    admin.site.unregister(User)
except admin.sites.NotRegistered:
    pass


@admin.register(User)
class CustomUserAdmin(BaseUserAdmin):
    list_display = (
        'username',
        'nama_pengguna',
        'email',
        'peran_badge',
        'status_aktif_badge',
    )
    list_filter = ()
    list_per_page = 25
    show_full_result_count = False

    @admin.display(description='Nama')
    def nama_pengguna(self, obj):
        return obj.get_full_name() or obj.first_name or '-'

    @admin.display(description='Peran', ordering='is_staff')
    def peran_badge(self, obj):
        if obj.is_superuser or obj.is_staff:
            return format_html('<span class="skp-badge {}">{}</span>', 'skp-badge-maroon', 'Admin')
        return format_html('<span class="skp-badge {}">{}</span>', 'skp-badge-muted', 'Dosen')

    @admin.display(description='Status', ordering='is_active')
    def status_aktif_badge(self, obj):
        return _render_status_badge(obj.is_active)
