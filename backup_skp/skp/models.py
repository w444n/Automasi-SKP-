
from django.db import models
from django.conf import settings
from django.core.exceptions import ValidationError
from datetime import date


# ==========================================
# MODEL DOSEN
# ==========================================

class Dosen(models.Model):

    nama_lengkap = models.CharField(max_length=255)

    nip = models.CharField(
        max_length=50,
        unique=True,
        null=True,
        blank=True
    )

    nidn = models.CharField(
        max_length=30,
        unique=True,
        null=True,
        blank=True
    )

    nuptk = models.CharField(
        max_length=30,
        unique=True,
        null=True,
        blank=True
    )

    email = models.EmailField(
        max_length=255,
        blank=True,
        null=True
    )

    kode_prodi = models.CharField(
        max_length=30,
        blank=True,
        null=True
    )

    homebase_prodi = models.CharField(
        max_length=255,
        blank=True,
        null=True
    )

    pangkat_golongan = models.CharField(
        max_length=100,
        blank=True,
        null=True
    )

    jabatan_fungsional = models.CharField(
        max_length=100,
        blank=True,
        null=True
    )

    tmt = models.DateField(
        null=True,
        blank=True,
        verbose_name="Tanggal Mulai Tugas (TMT)"
    )

    tmt_terverifikasi = models.BooleanField(
        default=False
    )

    aktif = models.BooleanField(default=True)

    wajib_ganti_password = models.BooleanField(default=True)

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='data_dosen'
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['nama_lengkap']
        verbose_name = 'Dosen'
        verbose_name_plural = 'Data Dosen'

    def __str__(self):
        return f"{self.nama_lengkap} ({self.nidn or self.nuptk or '-'})"

    # ==========================================
    # OTOMATISASI PERIODE SKP
    # ==========================================

    def buat_periode_skp_otomatis(self):

        if not self.tmt:
            return

        tahun_mulai = self.tmt.year
        tahun_sekarang = date.today().year

        for tahun in range(tahun_mulai, tahun_sekarang + 1):

            if tahun == tahun_mulai:
                tanggal_mulai = self.tmt
            else:
                tanggal_mulai = date(tahun, 1, 1)

            tanggal_selesai = date(tahun, 12, 31)

            PeriodeSKP.objects.get_or_create(
                dosen=self,
                tanggal_mulai=tanggal_mulai,
                defaults={
                    'nama_periode': f'SKP Tahun {tahun}',
                    'tahun': tahun,
                    'tanggal_selesai': tanggal_selesai,
                    'status': 'DRAFT',
                }
            )


# ==========================================
# MODEL PERIODE SKP
# ==========================================

class PeriodeSKP(models.Model):

    STATUS_CHOICES = [
        ('DRAFT', 'Draft'),
        ('DIBUKA', 'Dibuka'),
        ('DITUTUP', 'Ditutup'),
    ]

    dosen = models.ForeignKey(
        Dosen,
        on_delete=models.PROTECT,
        related_name='periode_skp'
    )

    nama_periode = models.CharField(max_length=100)

    tahun = models.PositiveIntegerField()

    tanggal_mulai = models.DateField()

    tanggal_selesai = models.DateField()

    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default='DRAFT'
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
                name='unique_periode_skp_dosen_mulai'
            )
        ]

    def clean(self):
        super().clean()

        if self.tanggal_mulai and self.tanggal_selesai:

            if self.tanggal_selesai < self.tanggal_mulai:
                raise ValidationError(
                    "Tanggal selesai tidak boleh lebih awal "
                    "dari tanggal mulai."
                )

    def __str__(self):
        return f"{self.nama_periode} - {self.tahun}"


# ==========================================
# MODEL KEGIATAN DOSEN
# ==========================================

class KegiatanDosen(models.Model):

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
        related_name='kegiatan_skp'
    )

    periode = models.ForeignKey(
        PeriodeSKP,
        on_delete=models.PROTECT,
        related_name='kegiatan'
    )

    kategori = models.CharField(
        max_length=20,
        choices=KATEGORI_CHOICES
    )

    kelompok_hasil = models.CharField(
        max_length=10,
        choices=KELOMPOK_CHOICES,
        default='UTAMA'
    )

    judul_kegiatan = models.CharField(max_length=255)

    uraian_kegiatan = models.TextField()

    indikator_target = models.TextField(
        blank=True,
        null=True
    )

    realisasi = models.TextField(
        blank=True,
        null=True
    )

    bukti_dukung = models.TextField(
        blank=True,
        null=True
    )

    detail_tambahan = models.JSONField(
        default=dict,
        blank=True
    )

    tanggal_kegiatan = models.DateField(
        blank=True,
        null=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['kategori', 'judul_kegiatan']

        verbose_name = 'Kegiatan Dosen'
        verbose_name_plural = 'Kegiatan Dosen'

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

    def __str__(self):
        return f"{self.judul_kegiatan} - {self.dosen.nama_lengkap}"
