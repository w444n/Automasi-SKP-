from django import forms
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.db import models
from django.urls import reverse
from django.utils.html import format_html

from .models import (
    DEFAULT_DOSEN_PASSWORD,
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
    status_dosen_tetap = forms.ChoiceField(
        label='Ikatan Kerja',
        choices=Dosen.IKATAN_KERJA_CHOICES,
        initial='Dosen Tetap',
        required=True,
    )

    class Meta:
        model = Dosen
        fields = '__all__'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.initial['jabatan_fungsional'] = self.instance.jabatan_normalisasi
            self.initial['status_dosen_tetap'] = Dosen.normalisasi_ikatan_kerja(self.instance.status_dosen_tetap)
        else:
            self.initial['jabatan_fungsional'] = 'Tenaga Pengajar'
            self.initial['status_dosen_tetap'] = 'Dosen Tetap'

    def clean_jabatan_fungsional(self):
        return Dosen.normalisasi_jabatan(self.cleaned_data.get('jabatan_fungsional'))

    def clean_status_dosen_tetap(self):
        return Dosen.normalisasi_ikatan_kerja(self.cleaned_data.get('status_dosen_tetap'))


def _ensure_dosen_tetap_account(dosen):
    """
    Membuat akun login User secara otomatis untuk Dosen Tetap aktif yang belum memiliki akun,
    menggunakan username NIDN/NUPTK/NIP dan sandi default Nusaputraku (wajib ganti password).
    Mengembalikan (user, created_username) atau (None, None).
    """
    if not dosen.aktif or not dosen.is_dosen_tetap or dosen.user_id:
        return None, None
    base_username = (dosen.nidn or dosen.nuptk or dosen.nip or '').strip()
    if not base_username:
        return None, None
    username = base_username
    if User.objects.filter(username=username).exists():
        username = f'{base_username}_{dosen.pk}'
        if User.objects.filter(username=username).exists():
            return None, None
    user = User(
        username=username,
        first_name=(dosen.nama_lengkap or '')[:150],
        email=dosen.email or '',
        is_active=True,
    )
    user.set_password(DEFAULT_DOSEN_PASSWORD)
    user.save()
    dosen.user = user
    dosen.wajib_ganti_password = True
    dosen.save(update_fields=['user', 'wajib_ganti_password', 'updated_at'])
    return user, username


@admin.register(Dosen)
class DosenAdmin(admin.ModelAdmin):
    form = DosenAdminForm
    formfield_overrides = DATE_INPUT_OVERRIDES
    list_display = (
        'nama_lengkap',
        'identitas_ringkas',
        'homebase_prodi',
        'ikatan_kerja_badge',
        'jabatan_fungsional',
        'tmt_jabatan_fungsional',
        'pengingat_jad_badge',
        'status_aktif_badge',
        'aksi_login_as',
    )
    list_select_related = ('user',)
    readonly_fields = ('tombol_login_as_detail',)
    search_fields = (
        'nama_lengkap',
        'nip',
        'nidn',
        'nuptk',
        'email',
        'homebase_prodi',
        'status_dosen_tetap',
        'jabatan_fungsional',
    )
    list_filter = ()
    actions = ('nonaktifkan_dosen', 'aktifkan_kembali_dosen', 'reset_password_default')
    fieldsets = (
        ('Identitas & Klasifikasi Dosen', {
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
            'description': 'Untuk Dosen Tetap Aktif yang belum memiliki akun, akun login otomatis dibuat saat Simpan (username NIDN/NUPTK, sandi default: Nusaputraku).',
            'fields': ('user', 'tombol_login_as_detail', 'is_tim_penilai_aa', 'aktif', 'wajib_ganti_password'),
        }),
    )
    ordering = ('nama_lengkap',)
    list_per_page = 25
    show_full_result_count = False

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if obj.aktif and obj.is_dosen_tetap and not obj.user_id:
            _, created_uname = _ensure_dosen_tetap_account(obj)
            if created_uname:
                self.message_user(
                    request,
                    f'Akun login otomatis dibuat untuk {obj.nama_lengkap} '
                    f'(Username: {created_uname} | Sandi default: {DEFAULT_DOSEN_PASSWORD} — pemberitahuan ganti password aktif).',
                )
        elif obj.user_id:
            u = obj.user
            if not (u.is_staff or u.is_superuser):
                should_active = bool(obj.aktif and obj.is_dosen_tetap)
                if u.is_active != should_active:
                    u.is_active = should_active
                    u.save(update_fields=['is_active'])

    @admin.action(description='Nonaktifkan Dosen (Berhenti — akun dinonaktifkan, arsip tetap tersimpan)')
    def nonaktifkan_dosen(self, request, queryset):
        dosen_list = list(queryset.select_related('user'))
        user_ids = [
            d.user_id for d in dosen_list
            if d.user_id and not (d.user.is_staff or d.user.is_superuser)
        ]
        count = queryset.update(aktif=False)
        if user_ids:
            User.objects.filter(pk__in=user_ids).update(is_active=False)
        self.message_user(
            request,
            f'{count} dosen berhasil dinonaktifkan (akun login dinonaktifkan, seluruh arsip dokumen tetap tersimpan aman).',
        )

    @admin.action(description='Aktifkan Kembali Dosen')
    def aktifkan_kembali_dosen(self, request, queryset):
        count = queryset.update(aktif=True)
        auto_created = 0
        for d in queryset.select_related('user'):
            if d.is_dosen_tetap:
                if d.user_id:
                    if not d.user.is_active:
                        d.user.is_active = True
                        d.user.save(update_fields=['is_active'])
                else:
                    _, created_uname = _ensure_dosen_tetap_account(d)
                    if created_uname:
                        auto_created += 1
        extra = f' ({auto_created} akun baru otomatis dibuat dengan sandi {DEFAULT_DOSEN_PASSWORD})' if auto_created else ''
        self.message_user(request, f'{count} dosen berhasil diaktifkan kembali{extra}.')

    @admin.action(description='Reset Password ke Sandi Default (Nusaputraku)')
    def reset_password_default(self, request, queryset):
        reset_count = 0
        for d in queryset.select_related('user'):
            if not d.is_dosen_tetap:
                continue
            if not d.user_id and d.aktif:
                _, created_uname = _ensure_dosen_tetap_account(d)
                if created_uname:
                    reset_count += 1
                continue
            if d.user_id and not (d.user.is_staff or d.user.is_superuser):
                d.user.set_password(DEFAULT_DOSEN_PASSWORD)
                d.user.save(update_fields=['password'])
                d.wajib_ganti_password = True
                d.save(update_fields=['wajib_ganti_password', 'updated_at'])
                reset_count += 1
        self.message_user(
            request,
            f'Password untuk {reset_count} dosen tetap berhasil direset ke "{DEFAULT_DOSEN_PASSWORD}" (pemberitahuan ganti password aktif).',
        )

    @admin.display(description='NIP / NIDN / NUPTK')
    def identitas_ringkas(self, obj):
        return obj.nidn or obj.nuptk or obj.nip or '-'

    @admin.display(description='Ikatan Kerja', ordering='status_dosen_tetap')
    def ikatan_kerja_badge(self, obj):
        if obj.is_dosen_tetap:
            return format_html('<span class="skp-badge skp-badge-maroon">{}</span>', 'Dosen Tetap')
        return format_html('<span class="skp-badge skp-badge-muted">{}</span>', 'Dosen Tidak Tetap')

    @admin.display(description='Pengingat 2 Thn JAD')
    def pengingat_jad_badge(self, obj):
        if not obj.aktif:
            return format_html('<span class="skp-badge skp-badge-muted">{}</span>', 'Tidak Aktif')
        if not obj.is_dosen_tetap:
            return format_html('<span class="skp-badge skp-badge-muted">{}</span>', 'Khusus Arsip')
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
        return _render_status_badge(obj.aktif, 'Aktif', 'Tidak Aktif')

    @admin.display(description='Aksi')
    def aksi_login_as(self, obj):
        if obj.aktif and obj.is_dosen_tetap and obj.user_id and obj.user.is_active:
            url = reverse('admin_login_as_dosen', args=[obj.pk])
            return format_html(
                '<button type="submit" formaction="{}" formmethod="post" formnovalidate '
                'class="skp-login-as-btn" title="Masuk sebagai {}">'
                '<i class="bi bi-box-arrow-in-right"></i> Login As</button>',
                url,
                obj.nama_lengkap,
            )
        return format_html('<span style="color:#9CA3AF;font-size:12px;">{}</span>', '-')

    @admin.display(description='Mode Login As')
    def tombol_login_as_detail(self, obj):
        if not obj or not obj.pk:
            return format_html(
                '<span style="color:#6B7280;font-size:12px;">{}</span>',
                'Simpan data dosen terlebih dahulu untuk menggunakan Login As.',
            )
        if obj.aktif and obj.is_dosen_tetap and obj.user_id and obj.user.is_active:
            url = reverse('admin_login_as_dosen', args=[obj.pk])
            return format_html(
                '<button type="submit" formaction="{}" formmethod="post" formnovalidate '
                'class="skp-login-as-btn"><i class="bi bi-box-arrow-in-right"></i> Login As {}</button> '
                '<span style="color:#6B7280;font-size:12px;margin-left:8px;">Masuk ke portal sebagai dosen ini untuk pengecekan.</span>',
                url,
                obj.nama_lengkap,
            )
        return format_html(
            '<span style="color:#9CA3AF;font-size:12px;">{}</span>',
            'Hanya tersedia untuk Dosen Tetap aktif yang memiliki akun login.',
        )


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
        ('Arsip Dokumen Dosen (SK Jabatan Fungsional / Ijazah / Serdos / Lainnya — Link Google Drive)', {
            'fields': (
                'dosen',
                'kategori',
                'judul',
                'nomor_dokumen',
                'tahun',
                'link_drive',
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

    @admin.display(description='Dokumen (Drive)')
    def tombol_unduh(self, obj):
        if obj.link_drive:
            return format_html(
                '<a class="button" href="{}" target="_blank" rel="noopener noreferrer" style="padding:4px 10px;font-size:0.78rem;">Buka Drive</a>',
                obj.link_drive,
            )
        if obj.file_dokumen:
            return format_html(
                '<a class="button" href="/admin/arsip-dokumen/{}/unduh/" download style="padding:4px 10px;font-size:0.78rem;">Unduh</a>',
                obj.pk,
            )
        return format_html('<span style="color:#9CA3AF;font-size:12px;">{}</span>', '-')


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
