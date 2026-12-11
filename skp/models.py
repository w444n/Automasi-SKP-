from datetime import date
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Q


MAX_SK_AA_PDF_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_FOTO_PROFIL_BYTES = 3 * 1024 * 1024  # 3 MB
ALLOWED_FOTO_PROFIL_EXTS = ('.jpg', '.jpeg', '.png', '.webp')
MAX_ARSIP_DOKUMEN_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_ARSIP_DOKUMEN_EXTS = ('.pdf', '.jpg', '.jpeg', '.png', '.webp', '.doc', '.docx')
DEFAULT_DOSEN_PASSWORD = 'Nusaputraku'


def validate_sk_aa_pdf(file_obj):
    if not file_obj:
        return
    name = (getattr(file_obj, 'name', '') or '').lower()
    if not name.endswith('.pdf'):
        raise ValidationError('File SK Asisten Ahli harus berformat PDF (.pdf).')
    size = getattr(file_obj, 'size', None)
    if size is not None and size > MAX_SK_AA_PDF_BYTES:
        raise ValidationError('Ukuran file SK Asisten Ahli maksimal 10 MB.')


def validate_foto_profil(file_obj):
    if not file_obj:
        return
    name = (getattr(file_obj, 'name', '') or '').lower()
    if not name.endswith(ALLOWED_FOTO_PROFIL_EXTS):
        raise ValidationError('Foto profil harus berformat JPG, JPEG, PNG, atau WEBP.')
    size = getattr(file_obj, 'size', None)
    if size is not None and size > MAX_FOTO_PROFIL_BYTES:
        raise ValidationError('Ukuran foto profil maksimal 3 MB.')


def validate_arsip_dokumen(file_obj):
    if not file_obj:
        return
    name = (getattr(file_obj, 'name', '') or '').lower()
    if not name.endswith(ALLOWED_ARSIP_DOKUMEN_EXTS):
        raise ValidationError('File arsip dokumen harus berformat PDF, JPG, PNG, WEBP, atau Word (.doc/.docx).')
    size = getattr(file_obj, 'size', None)
    if size is not None and size > MAX_ARSIP_DOKUMEN_BYTES:
        raise ValidationError('Ukuran file arsip dokumen maksimal 10 MB.')


def _tambah_tahun(tanggal_awal, jumlah_tahun):
    """Menambahkan jumlah tahun ke suatu tanggal dengan penanganan aman untuk 29 Februari."""
    try:
        return tanggal_awal.replace(year=tanggal_awal.year + jumlah_tahun)
    except ValueError:
        return tanggal_awal.replace(month=2, day=28, year=tanggal_awal.year + jumlah_tahun)


# ==========================================
# MODEL DOSEN
# ==========================================

class Dosen(models.Model):
    """Data profil dan kepegawaian dosen pemilik SKP."""

    nama_lengkap = models.CharField(max_length=255)

    foto_profil = models.ImageField(
        upload_to='foto_profil/',
        blank=True,
        null=True,
        validators=[validate_foto_profil],
        verbose_name='Foto Profil',
    )
    foto_profil_data = models.BinaryField(
        blank=True,
        null=True,
        editable=False,
    )
    foto_profil_mime = models.CharField(
        max_length=50,
        blank=True,
        default='',
    )
    foto_profil_nama = models.CharField(
        max_length=255,
        blank=True,
        default='',
    )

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
        verbose_name="Tanggal Mulai Tugas (TMT SKP)",
    )

    tmt_terverifikasi = models.BooleanField(default=False)

    # Field profil & kepegawaian khusus Jabatan Akademik Dosen (JAD)
    tmt_jabatan_fungsional = models.DateField(
        null=True,
        blank=True,
        verbose_name="TMT Jabatan Fungsional (JAD)",
    )

    tmt_pangkat_golongan = models.DateField(
        null=True,
        blank=True,
        verbose_name="TMT Pangkat / Golongan",
    )

    status_dosen_tetap = models.CharField(
        max_length=50,
        blank=True,
        default='Non PNS',
        verbose_name="Status Dosen Tetap",
    )

    JENIS_KELAMIN_CHOICES = [
        ('Laki-laki', 'Laki-laki'),
        ('Perempuan', 'Perempuan'),
    ]

    jenis_kelamin = models.CharField(
        max_length=20,
        choices=JENIS_KELAMIN_CHOICES,
        blank=True,
        default='',
        verbose_name="Jenis Kelamin",
    )

    tempat_lahir = models.CharField(
        max_length=120,
        blank=True,
        default='',
        verbose_name="Tempat Lahir",
    )

    tanggal_lahir = models.DateField(
        null=True,
        blank=True,
        verbose_name="Tanggal Lahir",
    )

    pendidikan_tertinggi = models.CharField(
        max_length=150,
        blank=True,
        default='',
        verbose_name="Pendidikan Tertinggi",
    )

    tahun_lulus_tertinggi = models.CharField(
        max_length=10,
        blank=True,
        default='',
        verbose_name="Tahun Lulus Pendidikan Tertinggi",
    )

    bidang_ilmu = models.CharField(
        max_length=255,
        blank=True,
        default='',
        verbose_name="Bidang Ilmu / Kepakaran",
    )

    fakultas = models.CharField(
        max_length=255,
        blank=True,
        default='',
        verbose_name="Fakultas",
    )

    is_tim_penilai_aa = models.BooleanField(
        default=False,
        verbose_name="Tim Validator & Asesor Asisten Ahli",
    )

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

    IKATAN_KERJA_CHOICES = [
        ('Dosen Tetap', 'Dosen Tetap'),
        ('Dosen Tidak Tetap', 'Dosen Tidak Tetap'),
    ]

    @classmethod
    def normalisasi_ikatan_kerja(cls, raw_value):
        """Menormalisasi ikatan kerja (PKWT & Tidak Tetap -> Dosen Tidak Tetap; lainnya -> Dosen Tetap)."""
        teks = (raw_value or '').strip().lower()
        if 'tidak tetap' in teks or 'pkwt' in teks or 'perjanjian kerja waktu tertentu' in teks:
            return 'Dosen Tidak Tetap'
        return 'Dosen Tetap'

    @property
    def is_dosen_tetap(self):
        return self.normalisasi_ikatan_kerja(self.status_dosen_tetap) == 'Dosen Tetap'

    JABATAN_URUTAN = (
        'Tenaga Pengajar',
        'Asisten Ahli',
        'Lektor',
        'Lektor Kepala',
        'Profesor/Guru Besar',
    )

    JABATAN_CHOICES = [(j, j) for j in JABATAN_URUTAN]

    JABATAN_NEXT_MAP = {
        'Tenaga Pengajar': 'Asisten Ahli',
        'Asisten Ahli': 'Lektor',
        'Lektor': 'Lektor Kepala',
        'Lektor Kepala': 'Profesor/Guru Besar',
        'Profesor/Guru Besar': None,
    }

    @classmethod
    def normalisasi_jabatan(cls, raw_value):
        """Menormalisasi teks jabatan fungsional ke jenjang baku (TP hingga Profesor/Guru Besar)."""
        teks = (raw_value or '').strip().lower()
        if not teks or teks in ('-', 'belum ada', 'tp', 'tenaga pengajar'):
            return 'Tenaga Pengajar'
        if 'profesor' in teks or 'guru besar' in teks:
            return 'Profesor/Guru Besar'
        if 'lektor kepala' in teks:
            return 'Lektor Kepala'
        if 'lektor' in teks:
            return 'Lektor'
        if 'asisten ahli' in teks or teks == 'aa':
            return 'Asisten Ahli'
        return 'Tenaga Pengajar'

    @property
    def jabatan_normalisasi(self):
        return self.normalisasi_jabatan(self.jabatan_fungsional)

    @property
    def jenjang_tujuan_tersedia(self):
        """Mengembalikan daftar jenjang JAD di atas jabatan akademik terakhir dosen (Opsi A)."""
        jab = self.jabatan_normalisasi
        try:
            idx = self.JABATAN_URUTAN.index(jab)
        except ValueError:
            idx = 0
        return list(self.JABATAN_URUTAN[idx + 1:])

    @property
    def info_kenaikan_jad(self):
        """
        Menghitung status pengingat kenaikan satu tingkat JAD berdasarkan
        aturan 2 tahun dari TMT Jabatan Fungsional (terpisah dari TMT SKP).
        """
        jabatan = self.jabatan_normalisasi
        berikutnya = self.JABATAN_NEXT_MAP.get(jabatan)
        tmt_jad = self.tmt_jabatan_fungsional
        hari_ini = date.today()

        if berikutnya is None:
            return {
                'jabatan_saat_ini': jabatan,
                'jabatan_berikutnya': None,
                'tmt_jad': tmt_jad,
                'target_tanggal': None,
                'status_kode': 'TERTINGGI',
                'status_label': 'Jenjang Tertinggi (Profesor/Guru Besar)',
                'badge_class': 'bg-primary',
                'hari_tersisa': None,
                'siap_ajukan': False,
                'pesan': 'Anda telah menduduki jenjang jabatan akademik tertinggi (Profesor/Guru Besar).',
            }

        if not tmt_jad:
            return {
                'jabatan_saat_ini': jabatan,
                'jabatan_berikutnya': berikutnya,
                'tmt_jad': None,
                'target_tanggal': None,
                'status_kode': 'BELUM_ADA_TMT',
                'status_label': 'TMT JAD Belum Diisi',
                'badge_class': 'bg-secondary',
                'hari_tersisa': None,
                'siap_ajukan': jabatan == 'Tenaga Pengajar',
                'pesan': (
                    f'TMT Jabatan Fungsional belum tercatat. '
                    f'Lengkapi melalui Admin atau ajukan kenaikan ke {berikutnya} sesuai ketentuan.'
                ),
            }

        target = _tambah_tahun(tmt_jad, 2)
        selisih_hari = (target - hari_ini).days

        if selisih_hari <= 0:
            lewat_hari = abs(selisih_hari)
            return {
                'jabatan_saat_ini': jabatan,
                'jabatan_berikutnya': berikutnya,
                'tmt_jad': tmt_jad,
                'target_tanggal': target,
                'status_kode': 'MEMENUHI',
                'status_label': f'Memenuhi 2 Tahun · Siap Naik ke {berikutnya}',
                'badge_class': 'bg-success',
                'hari_tersisa': 0,
                'lewat_hari': lewat_hari,
                'siap_ajukan': True,
                'pesan': (
                    f'Masa jabatan {jabatan} telah mencapai 2 tahun sejak '
                    f'{tmt_jad.strftime("%d/%m/%Y")}. Anda sudah memenuhi syarat kurun waktu '
                    f'untuk mengajukan kenaikan ke {berikutnya}.'
                ),
            }

        if selisih_hari <= 180:
            bulan_sisa = max(1, (selisih_hari + 15) // 30)
            return {
                'jabatan_saat_ini': jabatan,
                'jabatan_berikutnya': berikutnya,
                'tmt_jad': tmt_jad,
                'target_tanggal': target,
                'status_kode': 'MENDEKATI',
                'status_label': f'Mendekati 2 Tahun (±{bulan_sisa} bln lagi)',
                'badge_class': 'bg-warning text-dark',
                'hari_tersisa': selisih_hari,
                'siap_ajukan': False,
                'pesan': (
                    f'Target 2 tahun kenaikan ke {berikutnya} jatuh pada '
                    f'{target.strftime("%d/%m/%Y")} ({selisih_hari} hari lagi). '
                    f'Mulai persiapkan berkas pengajuan JAD Anda.'
                ),
            }

        return {
            'jabatan_saat_ini': jabatan,
            'jabatan_berikutnya': berikutnya,
            'tmt_jad': tmt_jad,
            'target_tanggal': target,
            'status_kode': 'BELUM_WAKTUNYA',
            'status_label': f'Menuju 2 Tahun ({target.strftime("%d %b %Y")})',
            'badge_class': 'bg-info text-dark',
            'hari_tersisa': selisih_hari,
            'siap_ajukan': False,
            'pesan': (
                f'Kurun waktu 2 tahun untuk kenaikan ke {berikutnya} terpenuhi pada '
                f'{target.strftime("%d/%m/%Y")} ({selisih_hari} hari lagi).'
            ),
        }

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

    @property
    def bisa_ajukan_aa(self):
        """True jika dosen berada di jenjang Tenaga Pengajar (berhak mengakses halaman Pengajuan Asisten Ahli)."""
        return 'Asisten Ahli' in self.jenjang_tujuan_tersedia

    @property
    def has_foto_profil(self):
        return bool(self.foto_profil_data or self.foto_profil)

    @property
    def foto_profil_version(self):
        if self.foto_profil_nama:
            return self.foto_profil_nama
        if self.foto_profil:
            return self.foto_profil.name
        return ''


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

    KATEGORI_PENGABDIAN_TREE = {
        'root': 'Pelaksanaan Pengabdian Kepada Masyarakat',
        'groups': [
            {
                'label': 'Melaksanakan pengembangan hasil pendidikan dan penelitian',
                'options': [
                    'Dimanfaatkan oleh Masyarakat Internasional/Industri atau Perusahaan Multinasional',
                    'Dimanfaatkan oleh Masyarakat Nasional/Industri atau Perusahaan Nasional/BUMN',
                    'Dimanfaatkan oleh Masyarakat Provinsi/Industri atau Perusahaan Daerah/BUMD/UMKM',
                    'Dimanfaatkan oleh Masyarakat Terbatas /Pada Industri atau Perusahaan tertentu',
                ],
            },
            {
                'label': 'Memberi pelayanan kepada masyarakat atau kegiatan lain yang menunjang pelaksanaan tugas umum pemerintah dan pembangunan',
                'options': [
                    'Berdasarkan bidang keahlian',
                    'Berdasarkan penugasan lembaga perguruan tinggi',
                    'Berdasarkan fungsi/jabatan',
                    'Pengurus Organisasi Sosial Kemasyarakatan',
                ],
            },
        ],
    }

    @classmethod
    def get_kategori_pelaksanaan_tree(cls, kategori):
        kat = (kategori or '').upper()
        if kat == 'PENGABDIAN':
            return cls.KATEGORI_PENGABDIAN_TREE
        return None

    @classmethod
    def get_kategori_pelaksanaan_options(cls, kategori):
        tree = cls.get_kategori_pelaksanaan_tree(kategori)
        if not tree:
            return []
        opts = []
        for grp in tree['groups']:
            opts.extend(grp['options'])
        return opts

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
    kategori_pelaksanaan = models.CharField(
        max_length=255,
        blank=True,
        default='',
        verbose_name='Kategori Kegiatan',
    )
    tahun_kegiatan = models.CharField(max_length=20, blank=True, default='')
    nomor_sk = models.CharField(max_length=500, blank=True, default='')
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
    link_drive_bukti = models.URLField(
        max_length=1000,
        blank=True,
        default='',
        verbose_name='Link Google Drive Bukti Dukung (Opsional)',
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
            parts = []
            if self.kategori_pelaksanaan:
                parts.append(f'Kategori: {self.kategori_pelaksanaan}')
            uraian = (self.uraian_kegiatan or '').strip()
            if uraian and self.tahun_kegiatan:
                parts.append(f'{uraian} (Tahun {self.tahun_kegiatan})')
            elif uraian:
                parts.append(uraian)
            elif self.tahun_kegiatan:
                parts.append(f'Tahun {self.tahun_kegiatan}')
            if parts:
                return '\n'.join(parts)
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
    file_dokumen = models.FileField(upload_to='dokumen_skp/%Y/', blank=True, null=True)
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


# ==========================================
# MODEL JABATAN AKADEMIK DOSEN (JAD)
# ==========================================

class PengajuanJAD(models.Model):
    """
    Pengajuan Jabatan Akademik Dosen (JAD).
    - Jalur LEKTOR_KE_ATAS: pembuatan & arsip 6 draft berkas Word untuk diajukan ke JAD PDDIKTI.
    - Jalur ASISTEN_AHLI: ekosistem pengajuan internal PTS (validasi, penilaian PAK, hingga SK Rektor).
    """

    JALUR_CHOICES = [
        ('ASISTEN_AHLI', 'Asisten Ahli (Internal PTS — SK Rektor)'),
        ('LEKTOR_KE_ATAS', 'Lektor / Lektor Kepala / Profesor/Guru Besar (JAD PDDIKTI)'),
    ]

    JABATAN_TUJUAN_CHOICES = [
        ('Asisten Ahli', 'Asisten Ahli'),
        ('Lektor', 'Lektor'),
        ('Lektor Kepala', 'Lektor Kepala'),
        ('Profesor/Guru Besar', 'Profesor/Guru Besar'),
    ]

    STATUS_CHOICES = [
        ('DRAFT', 'Draft'),
        ('DIAJUKAN', 'Diajukan'),
        ('REVISI', 'Revisi'),
        ('DISETUJUI', 'Disetujui'),
        ('SK_TERBIT', 'SK Terbit'),
    ]

    dosen = models.ForeignKey(
        Dosen,
        on_delete=models.CASCADE,
        related_name='pengajuan_jad',
    )

    jalur = models.CharField(
        max_length=20,
        choices=JALUR_CHOICES,
        default='LEKTOR_KE_ATAS',
    )

    jabatan_asal = models.CharField(max_length=100, blank=True, default='')
    jabatan_tujuan = models.CharField(
        max_length=50,
        choices=JABATAN_TUJUAN_CHOICES,
        default='Lektor',
    )

    bidang_ilmu = models.CharField(
        max_length=255,
        verbose_name='Bidang Ilmu / Kepakaran',
    )
    fakultas = models.CharField(max_length=255, blank=True, default='')
    prodi = models.CharField(max_length=255, blank=True, default='')

    # Tanggal per dokumen (6 berkas pengusulan)
    tanggal_ba_komite = models.DateField(null=True, blank=True, verbose_name='Tanggal BA Komite')
    tanggal_pakta_keabsahan = models.DateField(null=True, blank=True, verbose_name='Tanggal Pakta Keabsahan')
    tanggal_pakta_validasi = models.DateField(null=True, blank=True, verbose_name='Tanggal Pakta Validasi')
    tanggal_ba_senat = models.DateField(null=True, blank=True, verbose_name='Tanggal BA Senat')
    tanggal_surat_pengantar = models.DateField(null=True, blank=True, verbose_name='Tanggal Surat Pengantar')
    tanggal_pernyataan_pimpinan = models.DateField(null=True, blank=True, verbose_name='Tanggal Pernyataan Pimpinan')

    # Nomor surat opsional (bila kosong otomatis tampil titik-titik ..../ sesuai template)
    nomor_ba_senat_fakultas = models.CharField(max_length=120, blank=True, default='')
    tanggal_ba_senat_fakultas = models.DateField(null=True, blank=True)
    nomor_ba_komite = models.CharField(max_length=120, blank=True, default='')
    nomor_ba_senat = models.CharField(max_length=120, blank=True, default='')
    nomor_sper_validasi = models.CharField(max_length=120, blank=True, default='')
    nomor_sper_pimpinan = models.CharField(max_length=120, blank=True, default='')
    nomor_surat_pengantar = models.CharField(max_length=120, blank=True, default='')
    proporsi_penelitian = models.CharField(max_length=30, blank=True, default='40%')

    # Status & alur ekosistem Asisten Ahli
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='DRAFT',
    )
    catatan_penilai = models.TextField(blank=True, default='')
    berkas_pendukung = models.FileField(
        upload_to='jad_pendukung/%Y/',
        blank=True,
        null=True,
        verbose_name='Berkas Pendukung (Opsional)',
    )
    link_drive_berkas_pendukung = models.URLField(
        max_length=1000,
        blank=True,
        default='',
        verbose_name='Link Google Drive Berkas Pendukung (Opsional)',
    )
    # 7 Dokumen Pengajuan Khusus Jalur Asisten Ahli (6 Draft JAD + SKP via Link Google Drive)
    link_drive_ba_komite = models.URLField(
        max_length=1000,
        blank=True,
        default='',
        verbose_name='Link Drive BA Persetujuan Tim Komite Integritas Akademik',
    )
    link_drive_pakta_keabsahan = models.URLField(
        max_length=1000,
        blank=True,
        default='',
        verbose_name='Link Drive Pakta Integritas Keabsahan Karya Ilmiah',
    )
    link_drive_pakta_validasi = models.URLField(
        max_length=1000,
        blank=True,
        default='',
        verbose_name='Link Drive Pakta Integritas Pengesahan Validasi Karya Ilmiah',
    )
    link_drive_ba_senat = models.URLField(
        max_length=1000,
        blank=True,
        default='',
        verbose_name='Link Drive BA Persetujuan Senat Universitas',
    )
    link_drive_surat_pengantar = models.URLField(
        max_length=1000,
        blank=True,
        default='',
        verbose_name='Link Drive Surat Pengantar Pengusulan Jafung',
    )
    link_drive_pernyataan_pimpinan = models.URLField(
        max_length=1000,
        blank=True,
        default='',
        verbose_name='Link Drive Surat Pernyataan Pimpinan Perguruan Tinggi',
    )
    link_drive_skp = models.URLField(
        max_length=1000,
        blank=True,
        default='',
        verbose_name='Link Drive Dokumen SKP (Sasaran Kinerja Pegawai)',
    )
    diproses_oleh = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='pengajuan_jad_diproses',
    )
    diproses_pada = models.DateTimeField(null=True, blank=True)

    # Data Penilaian & Penetapan SK khusus Asisten Ahli
    masa_kerja_jabatan = models.CharField(max_length=100, blank=True, default='0 Bulan 0 Tahun')
    periode_konversi = models.CharField(max_length=150, blank=True, default='')
    masa_penilaian_ak = models.CharField(max_length=150, blank=True, default='')
    proporsi_penelitian_aa = models.CharField(max_length=30, blank=True, default='20.83%')
    kesimpulan_pak_prestasi = models.CharField(
        max_length=255,
        blank=True,
        default='Memenuhi proporsi AK Penelitian',
    )
    ak_pendidikan_formal = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        default=Decimal('150.00'),
    )
    ak_minimal_jenjang = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        default=Decimal('150.00'),
    )
    nomor_konversi_ak = models.CharField(max_length=120, blank=True, default='')
    nomor_pak_kumulatif = models.CharField(max_length=120, blank=True, default='')
    nomor_sk_rektor = models.CharField(max_length=120, blank=True, default='')
    tanggal_pak_prestasi = models.DateField(null=True, blank=True)
    tanggal_konversi_ak = models.DateField(null=True, blank=True)
    tanggal_akumulasi_ak = models.DateField(null=True, blank=True)
    tanggal_sk_rektor = models.DateField(null=True, blank=True)
    tmt_sk_aa = models.DateField(
        null=True,
        blank=True,
        verbose_name='TMT Pengangkatan Asisten Ahli',
    )
    file_sk_aa_pdf = models.FileField(
        upload_to='jad_sk_aa/%Y/',
        blank=True,
        null=True,
        validators=[validate_sk_aa_pdf],
        verbose_name='File SK Asisten Ahli (PDF, Maks. 10 MB)',
    )
    link_drive_sk_aa = models.URLField(
        max_length=1000,
        blank=True,
        default='',
        verbose_name='Link Google Drive SK Asisten Ahli',
    )
    riwayat_proses = models.JSONField(default=list, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    AA_DOKUMEN_DRIVE_FIELDS = (
        ('link_drive_ba_komite', '1. BA Persetujuan Tim Komite Integritas Akademik'),
        ('link_drive_pakta_keabsahan', '2. Pakta Integritas Keabsahan Karya Ilmiah'),
        ('link_drive_pakta_validasi', '3. Pakta Integritas Pengesahan Validasi Karya Ilmiah'),
        ('link_drive_ba_senat', '4. BA Persetujuan Senat Universitas'),
        ('link_drive_surat_pengantar', '5. Surat Pengantar Pengusulan Jafung'),
        ('link_drive_pernyataan_pimpinan', '6. Surat Pernyataan Pimpinan Perguruan Tinggi'),
        ('link_drive_skp', '7. Dokumen SKP (Sasaran Kinerja Pegawai)'),
    )

    ADMIN_TANGGAL_FIELDS = (
        'tanggal_ba_komite',
        'tanggal_pakta_keabsahan',
        'tanggal_pakta_validasi',
        'tanggal_ba_senat',
        'tanggal_surat_pengantar',
        'tanggal_pernyataan_pimpinan',
    )
    ADMIN_NOMOR_FIELDS = (
        'nomor_ba_komite',
        'nomor_ba_senat',
        'nomor_sper_validasi',
        'nomor_sper_pimpinan',
        'nomor_surat_pengantar',
    )

    @property
    def berkas_admin_lengkap(self):
        """True jika Admin sudah mengisi Tanggal Dokumen dan Nomor Surat pengajuan JAD."""
        has_tgl = any(getattr(self, f, None) for f in self.ADMIN_TANGGAL_FIELDS)
        has_no = any((getattr(self, f, '') or '').strip() for f in self.ADMIN_NOMOR_FIELDS)
        return has_tgl and has_no

    @property
    def aa_dokumen_drive_list(self):
        items = []
        for field_name, label in self.AA_DOKUMEN_DRIVE_FIELDS:
            url = (getattr(self, field_name, '') or '').strip()
            items.append({
                'field': field_name,
                'label': label,
                'url': url,
                'terisi': bool(url),
            })
        return items

    @property
    def aa_dokumen_drive_terisi_count(self):
        return sum(1 for item in self.aa_dokumen_drive_list if item['terisi'])

    @property
    def aa_dokumen_drive_lengkap(self):
        return self.aa_dokumen_drive_terisi_count == len(self.AA_DOKUMEN_DRIVE_FIELDS)

    @property
    def aa_dokumen_drive_kurang(self):
        return [item['label'] for item in self.aa_dokumen_drive_list if not item['terisi']]

    @property
    def sk_aa_link_tersedia(self):
        return bool((self.link_drive_sk_aa or '').strip())

    @property
    def sk_aa_bisa_diunduh_user(self):
        return (
            self.jalur == 'ASISTEN_AHLI'
            and self.status == 'SK_TERBIT'
            and (self.sk_aa_link_tersedia or bool(self.file_sk_aa_pdf))
        )

    class Meta:
        ordering = ['-updated_at', '-id']
        verbose_name = 'Pengajuan JAD'
        verbose_name_plural = 'Pengajuan JAD'
        indexes = [
            models.Index(fields=['dosen', '-created_at'], name='idx_jad_dosen_created'),
            models.Index(fields=['jalur', 'status'], name='idx_jad_jalur_status'),
        ]

    @property
    def total_ak_prestasi(self):
        return sum((item.ak_prestasi for item in self.item_pak_prestasi.all()), Decimal('0.00'))

    @property
    def total_ak_konversi(self):
        return sum((item.angka_kredit for item in self.item_konversi_kinerja.all()), Decimal('0.00'))

    @property
    def total_ak_kumulatif(self):
        return self.total_ak_konversi + self.total_ak_prestasi + (self.ak_pendidikan_formal or Decimal('0.00'))

    @property
    def kelebihan_ak(self):
        selisih = self.total_ak_kumulatif - (self.ak_minimal_jenjang or Decimal('150.00'))
        return selisih if selisih > 0 else Decimal('0.00')

    @property
    def kekurangan_ak(self):
        selisih = (self.ak_minimal_jenjang or Decimal('150.00')) - self.total_ak_kumulatif
        return selisih if selisih > 0 else Decimal('0.00')

    def __str__(self):
        return f"{self.dosen.nama_lengkap} -> {self.jabatan_tujuan} ({self.get_status_display()})"


class KaryaIlmiahJAD(models.Model):
    """Daftar jurnal / karya ilmiah pada pengajuan JAD."""

    pengajuan = models.ForeignKey(
        PengajuanJAD,
        on_delete=models.CASCADE,
        related_name='karya_ilmiah',
    )
    urutan = models.PositiveIntegerField(default=1)
    jenis_karya = models.CharField(
        max_length=150,
        verbose_name='Karya Ilmiah',
        help_text='Contoh: Jurnal Nasional Sinta 4 / Jurnal Internasional Scopus',
    )
    judul = models.TextField(verbose_name='Judul Karya Ilmiah')
    identitas_karya = models.TextField(
        blank=True,
        default='',
        verbose_name='Identitas Karya Ilmiah',
        help_text='Nama jurnal, volume, nomor, dan tanggal terbit (untuk Pakta Validasi)',
    )
    tautan = models.CharField(
        max_length=500,
        blank=True,
        default='',
        verbose_name='Tautan Karya Ilmiah (URL)',
    )

    class Meta:
        ordering = ['urutan', 'id']
        verbose_name = 'Karya Ilmiah JAD'
        verbose_name_plural = 'Karya Ilmiah JAD'

    def __str__(self):
        return f"{self.jenis_karya}: {self.judul[:60]}"


class ItemPAKPrestasiAA(models.Model):
    """Baris rincian PAK Prestasi per tahun pada penilaian Asisten Ahli."""

    pengajuan = models.ForeignKey(
        PengajuanJAD,
        on_delete=models.CASCADE,
        related_name='item_pak_prestasi',
    )
    tahun = models.CharField(max_length=20)
    batasan_ak = models.DecimalField(max_digits=7, decimal_places=2, default=Decimal('0.00'))
    ak_prestasi = models.DecimalField(max_digits=7, decimal_places=2, default=Decimal('0.00'))
    keterangan = models.CharField(max_length=255, default='Sesuai dalam Batasan AK')

    class Meta:
        ordering = ['tahun', 'id']
        verbose_name = 'Item PAK Prestasi AA'
        verbose_name_plural = 'Item PAK Prestasi AA'

    def __str__(self):
        return f"{self.tahun}: {self.ak_prestasi}"


class ItemKonversiKinerjaAA(models.Model):
    """Baris rincian Konversi Predikat Kinerja ke Angka Kredit pada penilaian Asisten Ahli."""

    PREDIKAT_CHOICES = [
        ('Baik Sekali', 'Baik Sekali (150%)'),
        ('Baik', 'Baik (100%)'),
        ('Cukup', 'Cukup (75%)'),
        ('Kurang', 'Kurang (50%)'),
    ]

    pengajuan = models.ForeignKey(
        PengajuanJAD,
        on_delete=models.CASCADE,
        related_name='item_konversi_kinerja',
    )
    predikat = models.CharField(max_length=50, choices=PREDIKAT_CHOICES, default='Baik')
    prosentase = models.CharField(max_length=20, default='100%')
    koefisien = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal('12.50'))
    angka_kredit = models.DecimalField(max_digits=7, decimal_places=2, default=Decimal('0.00'))

    class Meta:
        ordering = ['id']
        verbose_name = 'Item Konversi Kinerja AA'
        verbose_name_plural = 'Item Konversi Kinerja AA'

    def __str__(self):
        return f"{self.predikat} ({self.prosentase}) = {self.angka_kredit}"


class DokumenJAD(models.Model):
    """Arsip dokumen Word (.docx) hasil generate dari pengajuan JAD (Lektor+ maupun Asisten Ahli)."""

    JENIS_CHOICES = [
        ('BA_KOMITE', 'BA Persetujuan Tim Komite Integritas Akademik'),
        ('PAKTA_KEABSAHAN', 'Pakta Integritas Keabsahan Karya Ilmiah'),
        ('PAKTA_VALIDASI', 'Pakta Integritas Pengesahan Validasi Karya Ilmiah'),
        ('BA_SENAT', 'BA Persetujuan Senat Universitas'),
        ('SURAT_PENGANTAR', 'Surat Pengantar Pengusulan Jafung ke LLDIKTI IV'),
        ('PERNYATAAN_PIMPINAN', 'Surat Pernyataan Pimpinan Perguruan Tinggi'),
        ('AA_PAK_PRESTASI', 'Format PAK Prestasi (Asisten Ahli)'),
        ('AA_KONVERSI_AK', 'Konversi Predikat Kinerja ke Angka Kredit (AA)'),
        ('AA_AKUMULASI_AK', 'Akumulasi Angka Kredit / PAK Kumulatif (AA)'),
        ('AA_SK_REKTOR', 'SK Rektor Pengangkatan Pertama Asisten Ahli'),
    ]

    pengajuan = models.ForeignKey(
        PengajuanJAD,
        on_delete=models.CASCADE,
        related_name='dokumen_jad',
    )
    dosen = models.ForeignKey(
        Dosen,
        on_delete=models.CASCADE,
        related_name='dokumen_jad',
    )
    jenis_dokumen = models.CharField(max_length=40, choices=JENIS_CHOICES)
    nama_file = models.CharField(max_length=255)
    file_dokumen = models.FileField(upload_to='dokumen_jad/%Y/', blank=True, null=True)
    dibuat_oleh = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='dokumen_jad_dibuat',
    )
    dibuat_pada = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-dibuat_pada']
        verbose_name = 'Arsip Dokumen JAD'
        verbose_name_plural = 'Arsip Dokumen JAD'
        indexes = [
            models.Index(fields=['dosen', '-dibuat_pada'], name='idx_dokjad_dosen_dibuat'),
            models.Index(fields=['pengajuan', 'jenis_dokumen'], name='idx_dokjad_pengajuan_jenis'),
        ]

    def __str__(self):
        return f"{self.get_jenis_dokumen_display()} - {self.dosen.nama_lengkap}"


class Notifikasi(models.Model):
    """Notifikasi dua arah (Dosen ↔ Admin/Tim Penilai) untuk pemantauan JAD & SKP."""

    KATEGORI_CHOICES = [
        ('JAD_BARU', 'Pengajuan JAD Baru'),
        ('JAD_SIAP', 'Berkas JAD Siap Unduh'),
        ('AA_DIAJUKAN', 'Pengajuan Asisten Ahli'),
        ('AA_STATUS', 'Update Status Asisten Ahli'),
        ('SKP_PERIODE', 'Periode SKP Dibuka'),
        ('INFO', 'Informasi Sistem'),
    ]

    penerima = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifikasi_masuk',
    )
    kategori = models.CharField(max_length=25, choices=KATEGORI_CHOICES, default='INFO')
    judul = models.CharField(max_length=160)
    pesan = models.TextField(blank=True, default='')
    tautan = models.CharField(max_length=300, blank=True, default='')
    sudah_dibaca = models.BooleanField(default=False)
    dibuat_pada = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-dibuat_pada', '-id']
        verbose_name = 'Notifikasi'
        verbose_name_plural = 'Notifikasi'
        indexes = [
            models.Index(
                fields=['penerima', 'sudah_dibaca', '-dibuat_pada'],
                name='idx_notif_penerima_baca',
            ),
        ]

    def __str__(self):
        return f"[{self.get_kategori_display()}] {self.judul} -> {self.penerima}"


class Berita(models.Model):
    """Berita dan informasi resmi dari Admin untuk ditampilkan pada Dashboard semua dosen."""

    judul = models.CharField(max_length=200, verbose_name='Judul Berita')
    isi = models.TextField(verbose_name='Isi Informasi / Berita')
    tautan = models.URLField(
        max_length=500,
        blank=True,
        default='',
        verbose_name='Tautan Tambahan (Opsional)',
    )
    disematkan = models.BooleanField(default=False, verbose_name='Sematkan di Atas (Penting)')
    aktif = models.BooleanField(default=True, verbose_name='Tampilkan ke Dosen')
    dibuat_oleh = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='berita_dibuat',
    )
    dibuat_pada = models.DateTimeField(auto_now_add=True)
    diperbarui_pada = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-disematkan', '-dibuat_pada', '-id']
        verbose_name = 'Berita'
        verbose_name_plural = 'Berita'
        indexes = [
            models.Index(
                fields=['aktif', '-disematkan', '-dibuat_pada'],
                name='idx_berita_aktif_urut',
            ),
        ]

    def __str__(self):
        return self.judul


class ArsipDokumenDosen(models.Model):
    """
    Arsip Dokumen Penting Dosen (SK Jabatan Fungsional, Ijazah Dosen, Sertifikasi Dosen / Serdos)
    yang dapat diunggah dan diunduh oleh Dosen maupun Admin.
    """

    KATEGORI_CHOICES = [
        ('SK_JAFUNG', 'SK Jabatan Fungsional'),
        ('IJAZAH', 'Ijazah Dosen'),
        ('SERDOS', 'Sertifikasi Dosen (Serdos)'),
        ('LAINNYA', 'Lainnya'),
    ]

    dosen = models.ForeignKey(
        Dosen,
        on_delete=models.CASCADE,
        related_name='arsip_dokumen_pribadi',
    )
    kategori = models.CharField(
        max_length=30,
        choices=KATEGORI_CHOICES,
        verbose_name='Kategori Dokumen',
    )
    judul = models.CharField(
        max_length=200,
        verbose_name='Judul / Keterangan Dokumen',
    )
    nomor_dokumen = models.CharField(
        max_length=120,
        blank=True,
        default='',
        verbose_name='Nomor SK / Ijazah / Sertifikat (Opsional)',
    )
    tahun = models.CharField(
        max_length=10,
        blank=True,
        default='',
        verbose_name='Tahun (Opsional)',
    )
    file_dokumen = models.FileField(
        upload_to='arsip_dokumen/%Y/',
        blank=True,
        null=True,
        validators=[validate_arsip_dokumen],
        verbose_name='File Dokumen (Opsional / Legacy)',
    )
    link_drive = models.URLField(
        max_length=1000,
        blank=True,
        default='',
        verbose_name='Link Google Drive Dokumen',
    )
    nama_file = models.CharField(max_length=255, blank=True, default='')
    diunggah_oleh = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='arsip_dokumen_diunggah',
    )
    diunggah_pada = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-diunggah_pada', '-id']
        verbose_name = 'Arsip Dokumen'
        verbose_name_plural = 'Arsip Dokumen'
        indexes = [
            models.Index(
                fields=['dosen', 'kategori', '-diunggah_pada'],
                name='idx_arsipdok_dosen_kat',
            ),
        ]

    def save(self, *args, **kwargs):
        if self.file_dokumen and not self.nama_file:
            import os
            self.nama_file = os.path.basename(self.file_dokumen.name)[:255]
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.get_kategori_display()} - {self.judul} ({self.dosen.nama_lengkap})"


# ==========================================
# SIGNALS: AUTO-HAPUS NOTIFIKASI SAAT DATA DIHAPUS
# ==========================================

from django.db.models.signals import post_delete
from django.dispatch import receiver


@receiver(post_delete, sender=PengajuanJAD)
def _cleanup_notifikasi_pengajuan_jad(sender, instance, **kwargs):
    from .notifications import hapus_notifikasi_pengajuan_jad

    hapus_notifikasi_pengajuan_jad(instance.pk)


@receiver(post_delete, sender=PeriodeSKP)
def _cleanup_notifikasi_periode_skp(sender, instance, **kwargs):
    from .notifications import hapus_notifikasi_periode_skp

    hapus_notifikasi_periode_skp(instance.pk)


@receiver(post_delete, sender=DokumenSKP)
def _cleanup_notifikasi_dokumen_skp(sender, instance, **kwargs):
    from .notifications import hapus_notifikasi_dokumen_skp

    hapus_notifikasi_dokumen_skp(instance.pk)
