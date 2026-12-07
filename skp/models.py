from datetime import date

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Q


# ==========================================
# MODEL DOSEN
# ==========================================

class Dosen(models.Model):
    """Data profil dan kepegawaian dosen pemilik SKP."""

    nama_lengkap = models.CharField(max_length=255)

    nip = models.CharField(
        max_length=50,
        unique=True,
        null=True,
        blank=True,
    )

    nidn = models.CharField(
        max_length=30,
        unique=True,
        null=True,
        blank=True,
    )

    nuptk = models.CharField(
        max_length=30,
        unique=True,
        null=True,
        blank=True,
    )

    email = models.EmailField(
        max_length=255,
        blank=True,
        null=True,
    )

    kode_prodi = models.CharField(
        max_length=30,
        blank=True,
        null=True,
    )

    homebase_prodi = models.CharField(
        max_length=255,
        blank=True,
        null=True,
    )

    pangkat_golongan = models.CharField(
        max_length=100,
        blank=True,
        null=True,
    )

    jabatan_fungsional = models.CharField(
        max_length=100,
        blank=True,
        null=True,
    )

    tmt = models.DateField(
        null=True,
        blank=True,
        verbose_name="Tanggal Mulai Tugas (TMT)",
    )

    tmt_terverifikasi = models.BooleanField(default=False)

    aktif = models.BooleanField(default=True)

    wajib_ganti_password = models.BooleanField(default=True)

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='data_dosen',
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['nama_lengkap']
        verbose_name = 'Dosen'
        verbose_name_plural = 'Data Dosen'
        indexes = [
            models.Index(fields=['nama_lengkap'], name='idx_dosen_nama'),
            models.Index(fields=['aktif', 'nama_lengkap'], name='idx_dosen_aktif_nama'),
        ]

    def __str__(self):
        return f"{self.nama_lengkap} ({self.nidn or self.nuptk or self.nip or '-'})"

    def buat_periode_skp_otomatis(self):
        """Membuat periode SKP tahunan otomatis dari tahun TMT sampai tahun berjalan (bulk)."""
        if not self.tmt:
            return

        tahun_mulai = self.tmt.year
        tahun_sekarang = date.today().year
        if tahun_mulai > tahun_sekarang:
            return

        existing_dates = set(
            PeriodeSKP.objects.filter(dosen=self).values_list('tanggal_mulai', flat=True)
        )
        to_create = []
        for tahun in range(tahun_mulai, tahun_sekarang + 1):
            tanggal_mulai = self.tmt if tahun == tahun_mulai else date(tahun, 1, 1)
            if tanggal_mulai in existing_dates:
                continue
            to_create.append(
                PeriodeSKP(
                    dosen=self,
                    nama_periode=f'SKP Tahun {tahun}',
                    tahun=tahun,
                    tanggal_mulai=tanggal_mulai,
                    tanggal_selesai=date(tahun, 12, 31),
                    status='DRAFT',
                )
            )

        if to_create:
            PeriodeSKP.objects.bulk_create(to_create, ignore_conflicts=True)


def buat_periode_skp(dosen):
    """Helper kompatibilitas untuk memicu pembuatan periode SKP otomatis."""
    if dosen and dosen.tmt:
        dosen.buat_periode_skp_otomatis()


# ==========================================
# MODEL PERIODE SKP
# ==========================================

class PeriodeSKP(models.Model):
    """Periode SKP tahunan milik masing-masing dosen."""

    STATUS_CHOICES = [
        ('DRAFT', 'Draft'),
        ('DIBUKA', 'Dibuka'),
        ('DITUTUP', 'Ditutup'),
    ]
    STATUS_TERLIHAT_USER = ('DIBUKA', 'DITUTUP')

    dosen = models.ForeignKey(
        Dosen,
        on_delete=models.PROTECT,
        related_name='periode_skp',
    )

    nama_periode = models.CharField(max_length=100)
    tahun = models.PositiveIntegerField()
    tanggal_mulai = models.DateField()
    tanggal_selesai = models.DateField()

    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default='DRAFT',
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-tahun', 'tanggal_mulai']
        verbose_name = 'Periode SKP'
        verbose_name_plural = 'Periode SKP'
        constraints = [
            models.UniqueConstraint(
                fields=['dosen', 'tanggal_mulai'],
                name='unique_periode_skp_dosen_mulai',
            )
        ]
        indexes = [
            models.Index(
                fields=['dosen', 'status', '-tahun', 'tanggal_mulai'],
                name='idx_periode_dosen_status_order',
            ),
        ]

    def clean(self):
        super().clean()
        if self.tanggal_mulai and self.tanggal_selesai:
            if self.tanggal_selesai < self.tanggal_mulai:
                raise ValidationError(
                    "Tanggal selesai tidak boleh lebih awal dari tanggal mulai."
                )

    def __str__(self):
        return f"{self.nama_periode} - {self.tahun}"


# ==========================================
# MODEL KEGIATAN DOSEN
# ==========================================

class KegiatanDosen(models.Model):
    """Aktivitas Tridarma dan Penunjang dosen dalam suatu periode SKP."""

    KATEGORI_CHOICES = [
        ('PENGAJARAN', 'Pengajaran'),
        ('PENELITIAN', 'Penelitian'),
        ('PENGABDIAN', 'Pengabdian'),
        ('PENUNJANG', 'Penunjang'),
    ]

    KELOMPOK_CHOICES = [
        ('UTAMA', 'Utama'),
        ('TAMBAHAN', 'Tambahan'),
    ]

    dosen = models.ForeignKey(
        Dosen,
        on_delete=models.PROTECT,
        related_name='kegiatan_skp',
    )

    periode = models.ForeignKey(
        PeriodeSKP,
        on_delete=models.CASCADE,
        related_name='kegiatan',
    )

    kategori = models.CharField(
        max_length=20,
        choices=KATEGORI_CHOICES,
    )

    kelompok_hasil = models.CharField(
        max_length=10,
        choices=KELOMPOK_CHOICES,
        default='UTAMA',
    )

    judul_kegiatan = models.CharField(max_length=255, blank=True, default='')
    uraian_kegiatan = models.TextField(blank=True, default='')

    # Field khusus kategori Pengajaran (Periode Genap & Ganjil)
    periode_genap = models.CharField(max_length=255, blank=True, default='')
    uraian_genap = models.TextField(blank=True, default='')
    periode_ganjil = models.CharField(max_length=255, blank=True, default='')
    uraian_ganjil = models.TextField(blank=True, default='')

    # Field khusus kategori Penelitian
    judul_jurnal = models.CharField(max_length=255, blank=True, default='')
    indeks_jurnal = models.CharField(max_length=150, blank=True, default='')
    tautan_bukti = models.CharField(max_length=500, blank=True, default='')

    # Field khusus kategori Pengabdian & Penunjang
    tahun_kegiatan = models.CharField(max_length=20, blank=True, default='')
    nomor_sk = models.CharField(max_length=150, blank=True, default='')
    profesi_peran = models.CharField(max_length=150, blank=True, default='')

    indikator_target = models.TextField(blank=True, null=True)
    realisasi = models.TextField(blank=True, null=True)
    bukti_dukung = models.TextField(blank=True, null=True)
    file_bukti_dukung = models.FileField(
        upload_to='bukti_dukung/%Y/',
        blank=True,
        null=True,
        verbose_name='File Bukti Dukung (Opsional)',
    )

    detail_tambahan = models.JSONField(default=dict, blank=True)
    tanggal_kegiatan = models.DateField(blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['kategori', 'judul_kegiatan']
        verbose_name = 'Kegiatan Dosen'
        verbose_name_plural = 'Kegiatan Dosen'
        indexes = [
            models.Index(
                fields=['dosen', 'periode', 'kategori'],
                name='idx_kegiatan_dosen_per_kat',
            ),
        ]

    def clean(self):
        super().clean()

        if self.dosen_id and self.periode_id:
            if self.periode.dosen_id != self.dosen_id:
                raise ValidationError(
                    "Periode SKP bukan milik dosen yang dipilih."
                )

        if (
            self.tanggal_kegiatan
            and self.periode_id
            and not (
                self.periode.tanggal_mulai
                <= self.tanggal_kegiatan
                <= self.periode.tanggal_selesai
            )
        ):
            raise ValidationError(
                "Tanggal kegiatan berada di luar periode SKP."
            )

    @property
    def ringkasan_judul(self):
        if self.kategori == 'PENGAJARAN' and (self.periode_genap or self.periode_ganjil):
            parts = []
            if self.periode_genap:
                parts.append(f'Genap: {self.periode_genap}')
            if self.periode_ganjil:
                parts.append(f'Ganjil: {self.periode_ganjil}')
            return ' | '.join(parts)
        return self.judul_kegiatan or '-'

    @property
    def ringkasan_uraian(self):
        if self.kategori == 'PENGAJARAN':
            parts = []
            if self.uraian_genap:
                parts.append(f'Genap: {self.uraian_genap}')
            if self.uraian_ganjil:
                parts.append(f'Ganjil: {self.uraian_ganjil}')
            if parts:
                return '\n'.join(parts)
        elif self.kategori == 'PENELITIAN':
            parts = []
            if self.judul_jurnal:
                parts.append(f'Jurnal/Artikel: {self.judul_jurnal}')
            if self.indeks_jurnal:
                parts.append(f'Index/Akreditasi: {self.indeks_jurnal}')
            if parts:
                return ' · '.join(parts)
        elif self.kategori == 'PENGABDIAN':
            uraian = (self.uraian_kegiatan or '').strip()
            if self.tahun_kegiatan:
                return f'{uraian} (Tahun {self.tahun_kegiatan})'.strip() if uraian else f'Tahun {self.tahun_kegiatan}'
        elif self.kategori == 'PENUNJANG':
            if self.profesi_peran:
                return f'Profesi/Peran: {self.profesi_peran}'
        return self.uraian_kegiatan or self.indikator_target or '-'

    @property
    def ringkasan_bukti(self):
        if self.kategori == 'PENELITIAN' and self.tautan_bukti:
            return self.tautan_bukti
        if self.kategori == 'PENGABDIAN' and self.nomor_sk:
            return f'SK: {self.nomor_sk}'
        if self.kategori == 'PENUNJANG' and self.nomor_sk:
            return f'SK/Keanggotaan: {self.nomor_sk}'
        return self.bukti_dukung or '-'

    def __str__(self):
        return f"{self.ringkasan_judul} - {self.dosen.nama_lengkap}"


# ==========================================
# MODEL PEJABAT PENILAI SKP
# ==========================================

class PejabatPenilaiSKP(models.Model):
    """Identitas pejabat penilai kinerja yang dikelola melalui Django Admin."""

    nama_lengkap = models.CharField(max_length=255)
    nip = models.CharField(max_length=50, blank=True, null=True)
    nidn = models.CharField(max_length=30, blank=True, null=True)
    pangkat_golongan = models.CharField(max_length=100, blank=True, null=True)
    jabatan = models.CharField(max_length=100, blank=True, null=True)
    unit_kerja = models.CharField(max_length=255, blank=True, null=True)
    aktif = models.BooleanField(default=True)
    diperbarui_pada = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-aktif', 'nama_lengkap']
        verbose_name = 'Pejabat Penilai SKP'
        verbose_name_plural = 'Pejabat Penilai SKP'
        constraints = [
            models.UniqueConstraint(
                fields=['aktif'],
                condition=Q(aktif=True),
                name='unique_pejabat_penilai_aktif',
            )
        ]

    def save(self, *args, **kwargs):
        """Menjaga agar hanya terdapat maksimal satu pejabat penilai aktif."""
        with transaction.atomic():
            if self.aktif:
                qs = PejabatPenilaiSKP.objects.filter(aktif=True)
                if self.pk:
                    qs = qs.exclude(pk=self.pk)
                qs.update(aktif=False)
            super().save(*args, **kwargs)

    @classmethod
    def get_aktif(cls):
        """Mengembalikan pejabat penilai yang sedang aktif atau None."""
        return cls.objects.filter(aktif=True).first()

    def __str__(self):
        status = "Aktif" if self.aktif else "Nonaktif"
        return f"{self.nama_lengkap} ({self.jabatan or '-'}) - {status}"


# ==========================================
# MODEL DOKUMEN SKP
# ==========================================

class DokumenSKP(models.Model):
    """Riwayat dokumen Word SKP yang dihasilkan oleh dosen."""

    dosen = models.ForeignKey(
        Dosen,
        on_delete=models.PROTECT,
        related_name='dokumen_skp',
    )

    periode = models.ForeignKey(
        PeriodeSKP,
        on_delete=models.CASCADE,
        related_name='dokumen',
    )

    nama_file = models.CharField(max_length=255)
    file_dokumen = models.FileField(upload_to='dokumen_skp/%Y/')
    dibuat_pada = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-dibuat_pada']
        verbose_name = 'Dokumen SKP'
        verbose_name_plural = 'Riwayat Dokumen SKP'
        indexes = [
            models.Index(
                fields=['dosen', '-dibuat_pada'],
                name='idx_dokumen_dosen_dibuat',
            ),
        ]

    def __str__(self):
        return f"{self.nama_file} - {self.dosen.nama_lengkap}"
