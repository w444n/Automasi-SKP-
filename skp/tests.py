import shutil
import io
import tempfile
from datetime import date
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from docx import Document

from skp.models import (
    DokumenSKP,
    Dosen,
    KegiatanDosen,
    PejabatPenilaiSKP,
    PeriodeSKP,
)

User = get_user_model()


class SKPIntegrationTestCase(TestCase):
    def setUp(self):
        self.temp_media = tempfile.mkdtemp()
        self.media_override = override_settings(
            MEDIA_ROOT=self.temp_media,
            STORAGES={
                'default': {
                    'BACKEND': 'django.core.files.storage.FileSystemStorage',
                },
                'staticfiles': {
                    'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage',
                },
            },
        )
        self.media_override.enable()

        self.user_a = User.objects.create_user(
            username='0120200001',
            password='Nusaputraku',
            first_name='Dosen Satu',
        )
        self.dosen_a = Dosen.objects.create(
            nama_lengkap='Dr. Dosen Satu, M.Kom.',
            nip='0120200001',
            nidn='0401019001',
            nuptk='1111222233334444',
            email='dosen1@nusaputra.ac.id',
            kode_prodi='TI',
            homebase_prodi='Teknik Informatika',
            pangkat_golongan='Penata / III/c',
            jabatan_fungsional='Lektor',
            wajib_ganti_password=True,
            user=self.user_a,
        )

        self.user_b = User.objects.create_user(
            username='0120200002',
            password='PasswordAman99!',
            first_name='Dosen Dua',
        )
        self.dosen_b = Dosen.objects.create(
            nama_lengkap='Dosen Dua, M.T.',
            nip='0120200002',
            nidn=None,
            nuptk=None,
            email='dosen2@nusaputra.ac.id',
            homebase_prodi='Sistem Informasi',
            tmt=date(2025, 3, 1),
            wajib_ganti_password=False,
            user=self.user_b,
        )
        self.dosen_b.buat_periode_skp_otomatis()

    def tearDown(self):
        self.media_override.disable()
        shutil.rmtree(self.temp_media, ignore_errors=True)

    # ------------------------------------------
    # 1. PENGUJIAN AUTENTIKASI (3 IDENTITAS & PW)
    # ------------------------------------------

    def test_login_menggunakan_nidn_nuptk_nip_dan_redirect_ganti_password(self):
        for ident in ['0401019001', '1111222233334444', '0120200001']:
            self.client.logout()
            resp = self.client.post(
                reverse('login'),
                {'identifier': ident, 'password': 'Nusaputraku'},
            )
            self.assertRedirects(resp, reverse('dashboard'))

    def test_login_tanpa_nidn_dan_tanpa_nuptk_hanya_nip(self):
        resp = self.client.post(
            reverse('login'),
            {'identifier': '0120200002', 'password': 'PasswordAman99!'},
        )
        self.assertRedirects(resp, reverse('dashboard'))

    def test_login_tanpa_nidn_dengan_nuptk(self):
        user_c = User.objects.create_user(username='0120200003', password='Nusaputraku')
        Dosen.objects.create(
            nama_lengkap='Dosen Tiga',
            nip='0120200003',
            nidn=None,
            nuptk='9988776655443322',
            wajib_ganti_password=True,
            user=user_c,
        )
        resp = self.client.post(
            reverse('login'),
            {'identifier': '9988776655443322', 'password': 'Nusaputraku'},
        )
        self.assertRedirects(resp, reverse('dashboard'))

    def test_login_tanpa_nuptk_dengan_nidn(self):
        user_d = User.objects.create_user(username='0120200004', password='Nusaputraku')
        Dosen.objects.create(
            nama_lengkap='Dosen Empat',
            nip='0120200004',
            nidn='0499887766',
            nuptk=None,
            wajib_ganti_password=True,
            user=user_d,
        )
        resp = self.client.post(
            reverse('login'),
            {'identifier': '0499887766', 'password': 'Nusaputraku'},
        )
        self.assertRedirects(resp, reverse('dashboard'))

    def test_login_ditolak_identitas_tidak_terdaftar_atau_kosong(self):
        for bad in ['', '   ', '0000000000']:
            resp = self.client.post(
                reverse('login'),
                {'identifier': bad, 'password': 'Nusaputraku'},
            )
            self.assertEqual(resp.status_code, 200)
            self.assertFalse(resp.wsgi_request.user.is_authenticated)

    def test_login_ditolak_jika_identitas_ambigu_antar_dosen(self):
        user_x = User.objects.create_user(username='0120200099', password='Nusaputraku')
        Dosen.objects.create(
            nama_lengkap='Dosen Konflik',
            nip='0120200099',
            nidn='0120200001',  # sama dengan NIP dosen_a
            wajib_ganti_password=True,
            user=user_x,
        )
        resp = self.client.post(
            reverse('login'),
            {'identifier': '0120200001', 'password': 'Nusaputraku'},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'lebih dari satu akun dosen')
        self.assertFalse(resp.wsgi_request.user.is_authenticated)

    def test_wajib_ganti_password_blokir_dashboard_dan_simpan_session(self):
        self.client.post(
            reverse('login'),
            {'identifier': '0401019001', 'password': 'Nusaputraku'},
        )
        # Ganti password tidak memblokir dashboard, tetapi menampilkan pemberitahuan keamanan dengan tombol tutup (X)
        resp_dash = self.client.get(reverse('dashboard'))
        self.assertEqual(resp_dash.status_code, 200)
        self.assertContains(resp_dash, 'Pemberitahuan Keamanan')
        self.assertContains(resp_dash, reverse('ganti_password'))
        self.assertContains(resp_dash, reverse('tutup_peringatan_password'))

        # Tutup banner (X) -> banner hilang selama sesi ini tanpa harus ganti password
        resp_close = self.client.post(
            reverse('tutup_peringatan_password'),
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(resp_close.status_code, 200)
        resp_dash_closed = self.client.get(reverse('dashboard'))
        self.assertNotContains(resp_dash_closed, 'Pemberitahuan Keamanan')

        # Logout lalu login lagi dengan password default -> banner muncul kembali di login baru
        self.client.post(reverse('logout'))
        self.client.post(
            reverse('login'),
            {'identifier': '0401019001', 'password': 'Nusaputraku'},
        )
        resp_dash_relogin = self.client.get(reverse('dashboard'))
        self.assertContains(resp_dash_relogin, 'Pemberitahuan Keamanan')

        # Password lemah/tidak cocok harus ditolak
        resp_bad = self.client.post(
            reverse('ganti_password'),
            {'password_baru': '12345', 'konfirmasi_password': '12345'},
        )
        self.assertEqual(resp_bad.status_code, 200)

        # Ganti password valid -> session tetap aktif, redirect dashboard & pemberitahuan hilang
        resp_ok = self.client.post(
            reverse('ganti_password'),
            {
                'password_baru': 'SkpDosenBaru#2026',
                'konfirmasi_password': 'SkpDosenBaru#2026',
            },
        )
        self.assertRedirects(resp_ok, reverse('dashboard'))
        self.dosen_a.refresh_from_db()
        self.assertFalse(self.dosen_a.wajib_ganti_password)

        resp_dash_after = self.client.get(reverse('dashboard'))
        self.assertNotContains(resp_dash_after, 'Pemberitahuan Keamanan')

        # Logout via POST dan login kembali dengan password baru
        resp_logout = self.client.post(reverse('logout'))
        self.assertRedirects(resp_logout, reverse('login'))
        resp_relogin = self.client.post(
            reverse('login'),
            {'identifier': '0401019001', 'password': 'SkpDosenBaru#2026'},
        )
        self.assertRedirects(resp_relogin, reverse('dashboard'))

    def test_atur_password_awal_tidak_menimpa_akun_yang_sudah_ganti_password(self):
        old_hash_b = self.user_b.password
        call_command('atur_password_awal')
        self.user_b.refresh_from_db()
        self.user_a.refresh_from_db()
        self.assertEqual(self.user_b.password, old_hash_b)
        self.assertTrue(self.user_b.check_password('PasswordAman99!'))
        self.assertTrue(self.user_a.check_password('Nusaputraku'))

    # ------------------------------------------
    # 2. PROFIL, SINKRONISASI NIP & PERIODE OTOMATIS
    # ------------------------------------------

    def test_profil_sync_nip_ke_username_dan_buat_periode_otomatis(self):
        self.dosen_a.wajib_ganti_password = False
        self.dosen_a.save()
        self.client.force_login(self.user_a)

        resp = self.client.post(
            reverse('profil_dosen'),
            {
                'nama_lengkap': 'Dr. Dosen Satu Baru, M.Kom.',
                'nip': '0120209999',
                'nidn': '0401019001',
                'nuptk': '1111222233334444',
                'email': 'baru@nusaputra.ac.id',
                'kode_prodi': 'TI',
                'homebase_prodi': 'Teknik Informatika',
                'pangkat_golongan': 'Pembina / IV/a',
                'jabatan_fungsional': 'Lektor Kepala',
                'tmt': '2025-02-15',
            },
        )
        self.assertRedirects(resp, reverse('profil_dosen'))
        self.user_a.refresh_from_db()
        self.dosen_a.refresh_from_db()
        self.assertEqual(self.user_a.username, '0120209999')
        self.assertEqual(self.dosen_a.pangkat_golongan, 'Pembina / IV/a')

        periodes = PeriodeSKP.objects.filter(dosen=self.dosen_a).order_by('tahun')
        self.assertGreaterEqual(periodes.count(), 2)
        self.assertEqual(periodes[0].tanggal_mulai, date(2025, 2, 15))
        self.assertEqual(periodes[0].tanggal_selesai, date(2025, 12, 31))
        self.assertEqual(periodes[1].tanggal_mulai, date(2026, 1, 1))
        self.assertEqual(periodes[1].tanggal_selesai, date(2026, 12, 31))

    # ------------------------------------------
    # 3. KEGIATAN, AKSES ANTARDOSEN, REKAP, PEJABAT & DOCX
    # ------------------------------------------

    def test_crud_kegiatan_akses_antardosen_rekap_pejabat_dan_generate_docx(self):
        periode_b = PeriodeSKP.objects.filter(dosen=self.dosen_b, tahun=2025).first()
        self.assertIsNotNone(periode_b)
        periode_b.status = 'DIBUKA'
        periode_b.save(update_fields=['status'])

        # Login sebagai dosen_b
        self.client.force_login(self.user_b)

        # Cek layout dan label form masing-masing 4 kategori
        resp_get_ajar = self.client.get(reverse('daftar_kegiatan', args=[periode_b.id, 'pengajaran']))
        self.assertContains(resp_get_ajar, 'Periode Genap')
        self.assertContains(resp_get_ajar, 'Periode Ganjil')
        self.assertContains(resp_get_ajar, 'Uraian Kegiatan Perkuliahan &amp; Capaian Pembelajaran Matakuliah (CPMK)')
        self.assertContains(resp_get_ajar, 'col-md-6')
        self.assertNotContains(resp_get_ajar, 'Realisasi Kinerja')
        self.assertNotContains(resp_get_ajar, 'Rincian Tambahan')

        resp_get_teliti = self.client.get(reverse('daftar_kegiatan', args=[periode_b.id, 'penelitian']))
        self.assertContains(resp_get_teliti, 'Judul Kegiatan')
        self.assertContains(resp_get_teliti, 'Judul Jurnal/Artikel')
        self.assertContains(resp_get_teliti, 'Index / Akreditasi Jurnal')
        self.assertContains(resp_get_teliti, 'Bukti Pendukung Tautan Jurnal/Artikel')
        self.assertContains(resp_get_teliti, 'col-12')

        resp_get_abdi = self.client.get(reverse('daftar_kegiatan', args=[periode_b.id, 'pengabdian']))
        self.assertContains(resp_get_abdi, 'Judul Kegiatan')
        self.assertContains(resp_get_abdi, 'Uraian Kegiatan &amp; Lokasi')
        self.assertContains(resp_get_abdi, 'Tahun Kegiatan')
        self.assertContains(resp_get_abdi, 'Nomor SK Penugasan')
        self.assertContains(resp_get_abdi, 'col-12')

        resp_get_tunjang = self.client.get(reverse('daftar_kegiatan', args=[periode_b.id, 'penunjang']))
        self.assertContains(resp_get_tunjang, 'Judul Kegiatan/Organisasi')
        self.assertContains(resp_get_tunjang, 'Profesi/Peran')
        self.assertContains(resp_get_tunjang, 'Nomor SK Penugasan/Keanggotaan')
        self.assertContains(resp_get_tunjang, 'col-12')

        # Tambah kegiatan untuk ke-4 kategori via POST form baru
        resp_add = self.client.post(
            reverse('daftar_kegiatan', args=[periode_b.id, 'pengajaran']),
            {
                'periode_genap': 'Mengajar Pemrograman Web (Genap)',
                'periode_ganjil': 'Mengajar Basis Data (Ganjil)',
                'uraian_genap': 'Perkuliahan dan CPMK Pemrograman Web 3 SKS.',
                'uraian_ganjil': 'Perkuliahan dan CPMK Basis Data 3 SKS.',
            },
        )
        self.assertRedirects(
            resp_add,
            reverse('daftar_kegiatan', args=[periode_b.id, 'pengajaran']),
        )

        resp_add_teliti = self.client.post(
            reverse('daftar_kegiatan', args=[periode_b.id, 'penelitian']),
            {
                'judul_kegiatan': 'Publikasi Jurnal Sinta 2',
                'judul_jurnal': 'Implementasi AI untuk Pembelajaran',
                'indeks_jurnal': 'Sinta 2',
                'tautan_bukti': 'https://contoh.ac.id/jurnal',
            },
        )
        self.assertRedirects(
            resp_add_teliti,
            reverse('daftar_kegiatan', args=[periode_b.id, 'penelitian']),
        )

        resp_add_abdi = self.client.post(
            reverse('daftar_kegiatan', args=[periode_b.id, 'pengabdian']),
            {
                'judul_kegiatan': 'Pelatihan Digital UMKM',
                'uraian_kegiatan': 'Melatih pelaku UMKM di Kota Sukabumi.',
                'tahun_kegiatan': '2025',
                'nomor_sk': 'SK-LPPM/012/2025',
            },
        )
        self.assertRedirects(
            resp_add_abdi,
            reverse('daftar_kegiatan', args=[periode_b.id, 'pengabdian']),
        )

        resp_add_tunjang = self.client.post(
            reverse('daftar_kegiatan', args=[periode_b.id, 'penunjang']),
            {
                'judul_kegiatan': 'Asosiasi APTIKOM',
                'profesi_peran': 'Anggota',
                'nomor_sk': 'SK-APTIKOM/001/2025',
            },
        )
        self.assertRedirects(
            resp_add_tunjang,
            reverse('daftar_kegiatan', args=[periode_b.id, 'penunjang']),
        )
        keg_penunjang = KegiatanDosen.objects.get(dosen=self.dosen_b, kategori='PENUNJANG')

        # Edit kegiatan penunjang
        resp_edit = self.client.post(
            reverse('edit_kegiatan', args=[keg_penunjang.id]),
            {
                'judul_kegiatan': 'Anggota Aktif APTIKOM',
                'profesi_peran': 'Pengurus Bidang Riset',
                'nomor_sk': 'SK-APTIKOM/099/2025',
            },
        )
        self.assertRedirects(
            resp_edit,
            reverse('daftar_kegiatan', args=[periode_b.id, 'penunjang']),
        )

        # Cek halaman Rekap
        resp_rekap = self.client.get(reverse('rekap_skp', args=[periode_b.id]))
        self.assertEqual(resp_rekap.status_code, 200)
        self.assertContains(resp_rekap, 'Hasil Kerja Utama (3)')
        self.assertContains(resp_rekap, 'Hasil Kerja Tambahan (1)')
        self.assertContains(resp_rekap, 'Mengajar Pemrograman Web (Genap)')
        self.assertContains(resp_rekap, 'Implementasi AI untuk Pembelajaran')
        self.assertContains(resp_rekap, 'SK-LPPM/012/2025')
        self.assertContains(resp_rekap, 'Pengurus Bidang Riset')

        # Tanpa PejabatPenilaiSKP aktif -> generate harus ditolak
        resp_gen_fail = self.client.post(reverse('generate_skp', args=[periode_b.id]))
        self.assertRedirects(resp_gen_fail, reverse('rekap_skp', args=[periode_b.id]))
        self.assertEqual(DokumenSKP.objects.count(), 0)

        # Hanya 1 PejabatPenilaiSKP aktif yang diizinkan
        p1 = PejabatPenilaiSKP.objects.create(
            nama_lengkap='Pejabat Lama, M.M.',
            nip='19700101',
            nidn='0400000001',
            pangkat_golongan='Pembina / IV/a',
            jabatan='Dekan',
            unit_kerja='Fakultas Teknik',
            aktif=True,
        )
        p2 = PejabatPenilaiSKP.objects.create(
            nama_lengkap='Dr. Pejabat Aktif, M.T.',
            nip='19750505',
            nidn='0400000002',
            pangkat_golongan='Pembina Utama Muda / IV/c',
            jabatan='Rektor',
            unit_kerja='Universitas Nusa Putra',
            aktif=True,
        )
        p1.refresh_from_db()
        self.assertFalse(p1.aktif)
        self.assertTrue(p2.aktif)

        # Generate Word SKP
        resp_gen_ok = self.client.post(reverse('generate_skp', args=[periode_b.id]))
        self.assertEqual(resp_gen_ok.status_code, 200)
        self.assertIn(
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            resp_gen_ok['Content-Type'],
        )
        self.assertEqual(DokumenSKP.objects.filter(dosen=self.dosen_b).count(), 1)
        dok = DokumenSKP.objects.get(dosen=self.dosen_b)

        # Verifikasi struktur DOCX hasil generate
        generated = Document(BytesIO(resp_gen_ok.content))
        self.assertEqual(len(generated.tables), 12)
        self.assertEqual(generated.tables[0].cell(1, 2).text, 'Dosen Dua, M.T.')
        self.assertEqual(generated.tables[0].cell(1, 5).text, 'Dr. Pejabat Aktif, M.T.')
        self.assertEqual(generated.tables[1].rows[1].cells[0].text, 'A. Utama')
        self.assertEqual(generated.tables[1].rows[5].cells[0].text, 'B. Tambahan')
        self.assertIn('Mengajar Pemrograman Web', generated.tables[1].rows[2].cells[1].text)
        self.assertIn('Publikasi Jurnal Sinta 2', generated.tables[1].rows[3].cells[1].text)
        self.assertIn('Pelatihan Digital UMKM', generated.tables[1].rows[4].cells[1].text)
        self.assertIn('Anggota Aktif APTIKOM', generated.tables[1].rows[6].cells[1].text)
        # Pastikan header B. Tambahan pada Tabel 8 baris 2 tidak tertimpa, umpan balik template
        # tetap dipertahankan, dan paragraf hasil kerja rata kiri-kanan (JUSTIFY)!
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        self.assertEqual(generated.tables[8].rows[2].cells[0].text, 'B. Tambahan')
        self.assertIn('Mengajar Pemrograman Web', generated.tables[7].rows[0].cells[1].text)
        self.assertIn('Publikasi Jurnal Sinta 2', generated.tables[8].rows[0].cells[1].text)
        self.assertIn('Pelatihan Digital UMKM', generated.tables[8].rows[1].cells[1].text)
        self.assertIn('Anggota Aktif APTIKOM', generated.tables[8].rows[3].cells[1].text)
        self.assertEqual(generated.tables[1].rows[2].cells[1].paragraphs[-1].alignment, WD_ALIGN_PARAGRAPH.JUSTIFY)
        self.assertEqual(generated.tables[7].rows[0].cells[2].paragraphs[0].alignment, WD_ALIGN_PARAGRAPH.JUSTIFY)
        self.assertEqual(generated.tables[11].rows[0].cells[1].text, 'Sesuai Ekspektasi')
        self.assertEqual(generated.tables[11].rows[1].cells[1].text, 'Baik/Baik Sekali')

        # Cek halaman Arsip Dokumen & Unduh Dokumen SKP milik sendiri
        resp_riwayat = self.client.get(reverse('riwayat_dokumen'))
        self.assertEqual(resp_riwayat.status_code, 200)
        self.assertContains(resp_riwayat, 'Arsip Dokumen')
        self.assertNotContains(resp_riwayat, 'Arsip Dokumen SKP (Word)')
        resp_unduh = self.client.get(reverse('unduh_dokumen', args=[dok.id]))
        self.assertEqual(resp_unduh.status_code, 200)
        resp_unduh.close()

        # Pembatasan akses antardosen: dosen_a tidak boleh akses periode/kegiatan/dokumen dosen_b
        self.dosen_a.wajib_ganti_password = False
        self.dosen_a.save()
        self.client.force_login(self.user_a)
        self.assertEqual(self.client.get(reverse('rekap_skp', args=[periode_b.id])).status_code, 404)
        self.assertEqual(self.client.get(reverse('edit_kegiatan', args=[keg_penunjang.id])).status_code, 404)
        self.assertEqual(self.client.post(reverse('hapus_kegiatan', args=[keg_penunjang.id])).status_code, 404)
        self.assertEqual(self.client.get(reverse('unduh_dokumen', args=[dok.id])).status_code, 404)
        self.assertEqual(self.client.post(reverse('generate_skp', args=[periode_b.id])).status_code, 404)

        # Hapus kegiatan sebagai pemilik (dosen_b)
        self.client.force_login(self.user_b)
        resp_del = self.client.post(reverse('hapus_kegiatan', args=[keg_penunjang.id]))
        self.assertRedirects(resp_del, reverse('daftar_kegiatan', args=[periode_b.id, 'penunjang']))
        self.assertFalse(KegiatanDosen.objects.filter(pk=keg_penunjang.id).exists())

    def test_tema_maroon_frontend_dan_admin_terpasang(self):
        judul = 'Jabatan Akademik Dosen Universitas Nusa Putra'
        judul_admin = 'Jabatan Akademik Dosen Universitas Nusa Putra (Admin)'
        resp_login = self.client.get(reverse('login'))
        self.assertEqual(resp_login.status_code, 200)
        self.assertContains(resp_login, '#7E1A4C')
        self.assertContains(resp_login, '#5C1136')
        self.assertContains(resp_login, judul)
        self.assertContains(resp_login, 'skpPageLoader')
        self.assertContains(resp_login, 'login-glass-card')
        self.assertContains(resp_login, reverse('bg_kampus_image'))

        resp_bg = self.client.get(reverse('bg_kampus_image'))
        self.assertEqual(resp_bg.status_code, 200)
        self.assertEqual(resp_bg['Content-Type'], 'image/jpeg')
        self.assertIn('max-age=31536000', resp_bg['Cache-Control'])

        resp_logo_png = self.client.get(reverse('logo_icon_png'))
        self.assertEqual(resp_logo_png.status_code, 200)
        self.assertEqual(resp_logo_png['Content-Type'], 'image/png')
        self.assertIn('max-age=31536000', resp_logo_png['Cache-Control'])

        resp_fav = self.client.get(reverse('favicon_ico'))
        self.assertEqual(resp_fav.status_code, 200)
        self.assertEqual(resp_fav['Content-Type'], 'image/x-icon')

        self.assertContains(resp_login, reverse('logo_icon_png'))
        self.assertContains(resp_login, reverse('favicon_ico'))
        self.assertContains(resp_login, 'Portal Login Dosen')
        self.assertNotContains(resp_login, 'Portal Login Dosen &amp; Administrator')
        self.assertContains(resp_login, 'border: 1px solid #E5E7EB')

        resp_admin = self.client.get('/admin/login/')
        self.assertEqual(resp_admin.status_code, 200)
        self.assertContains(resp_admin, '#7E1A4C')
        self.assertContains(resp_admin, '#1F2937')
        self.assertContains(resp_admin, judul_admin)
        self.assertContains(resp_admin, reverse('logo_icon_png'))
        self.assertContains(resp_admin, 'skpPageLoader')
        self.assertNotContains(resp_admin, 'dark_mode.css')

    def test_sesi_admin_dan_user_terpisah_dan_next_redirect(self):
        admin_user = User.objects.create_superuser(
            username='admin_uji',
            email='admin@nusaputra.ac.id',
            password='AdminPassword#2026',
        )

        # Login admin di /admin/login/ dan login dosen di portal user dalam browser/client yang sama
        resp_admin_login = self.client.post(
            '/admin/login/',
            {'username': 'admin_uji', 'password': 'AdminPassword#2026', 'next': '/admin/'},
        )
        self.assertRedirects(resp_admin_login, '/admin/')

        resp_user_login = self.client.post(
            reverse('login'),
            {'identifier': '0120200002', 'password': 'PasswordAman99!'},
        )
        self.assertRedirects(resp_user_login, reverse('dashboard'))

        # Kedua sesi tetap aktif bersamaan tanpa saling menimpa
        self.assertIn('skp_admin_sessionid', self.client.cookies)
        self.assertIn('sessionid', self.client.cookies)
        self.assertEqual(self.client.get(reverse('admin:index')).status_code, 200)
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)
        self.assertEqual(self.client.get(reverse('profil_dosen')).status_code, 200)
        self.assertEqual(self.client.get(reverse('periode_skp')).status_code, 200)

        # Logout portal user tidak menghapus sesi admin
        resp_user_logout = self.client.post(reverse('logout'))
        self.assertRedirects(resp_user_logout, reverse('login'))
        self.assertEqual(self.client.get(reverse('admin:index')).status_code, 200)

        # Akun staff tanpa data dosen yang mengakses dashboard diarahkan ke login user, bukan admin
        self.client.force_login(admin_user)
        resp_dash = self.client.get(reverse('dashboard'))
        self.assertRedirects(resp_dash, reverse('login'))

        # Uji ?next= redirect saat dosen login (termasuk ?next=/admin/ yang harus diabaikan)
        self.client.logout()
        target = reverse('profil_dosen')
        resp_next = self.client.post(
            f"{reverse('login')}?next={target}",
            {'identifier': '0120200002', 'password': 'PasswordAman99!'},
        )
        self.assertRedirects(resp_next, target)
        self.assertFalse(self.client.session.get_expire_at_browser_close())

        self.client.post(reverse('logout'))
        resp_next_admin = self.client.post(
            f"{reverse('login')}?next=/admin/",
            {'identifier': '0120200002', 'password': 'PasswordAman99!'},
        )
        self.assertRedirects(resp_next_admin, reverse('dashboard'))

        # Login admin melalui portal login yang sama ('/') tanpa menimpa sesi dosen yang aktif
        resp_portal_admin = self.client.post(
            reverse('login'),
            {'identifier': 'admin_uji', 'password': 'AdminPassword#2026'},
        )
        self.assertRedirects(resp_portal_admin, reverse('admin:index'))
        self.assertEqual(self.client.get(reverse('admin:index')).status_code, 200)
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)

        # Logout admin mengarahkan ke portal login utama dan tetap menjaga sesi dosen yang aktif
        resp_admin_logout = self.client.post(
            reverse('admin:logout'),
            {'next': reverse('login')},
        )
        self.assertRedirects(
            resp_admin_logout,
            reverse('login'),
            fetch_redirect_response=False,
        )
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)
        self.assertEqual(self.client.get(reverse('admin:index')).status_code, 302)

        # Jika dosen juga logout, portal login utama kembali tampil (200)
        self.client.post(reverse('logout'))
        self.assertEqual(self.client.get(reverse('login')).status_code, 200)

    def test_dashboard_admin_mengikuti_tampilan_dashboard_user(self):
        User.objects.create_superuser(
            username='admin_tampilan',
            email='admin_tampilan@nusaputra.ac.id',
            password='AdminPassword#2026',
        )
        self.client.post(
            '/admin/login/',
            {'username': 'admin_tampilan', 'password': 'AdminPassword#2026', 'next': '/admin/'},
        )

        with CaptureQueriesContext(connection) as queries:
            resp_admin_index = self.client.get(reverse('admin:index'))

        self.assertEqual(resp_admin_index.status_code, 200)
        self.assertNotContains(resp_admin_index, 'Dashboard Admin')
        self.assertNotContains(resp_admin_index, 'Selamat datang,')
        self.assertContains(resp_admin_index, 'card-skp')
        self.assertContains(resp_admin_index, 'stat-value')
        self.assertContains(resp_admin_index, 'Jabatan Akademik &amp; Arsip')
        self.assertContains(resp_admin_index, 'Data Master, SKP &amp; Informasi')
        self.assertContains(resp_admin_index, 'Aktivitas Terbaru')
        self.assertContains(resp_admin_index, 'navbar-skp')
        self.assertContains(resp_admin_index, '#7E1A4C')
        self.assertContains(resp_admin_index, 'skpPageLoader')
        self.assertNotContains(resp_admin_index, 'skpLoaderUntil')
        self.assertContains(resp_admin_index, reverse('admin:skp_dosen_changelist'))

        # Dashboard admin hanya menjalankan maksimal 4 query total (auth, ringkasan+pejabat tunggal, log, notifikasi)
        self.assertLessEqual(len(queries), 4)

        # Halaman kelola data admin memuat quicknav ramah pengguna, badge teks (tanpa icon-yes.svg),
        # tanpa filter sidebar, tanpa request static 404, serta combobox modern untuk Periode SKP
        resp_admin_dosen = self.client.get(reverse('admin:skp_dosen_changelist'))
        self.assertEqual(resp_admin_dosen.status_code, 200)
        self.assertContains(resp_admin_dosen, 'skp-admin-quicknav')
        self.assertContains(resp_admin_dosen, 'skp-badge-success')
        self.assertNotContains(resp_admin_dosen, 'icon-yes.svg')
        self.assertNotContains(resp_admin_dosen, 'id="changelist-filter"')
        self.assertNotContains(resp_admin_dosen, '/static/admin/css/')
        self.assertNotContains(resp_admin_dosen, '/static/admin/js/')
        self.assertContains(resp_admin_dosen, 'skpPageLoader')
        self.assertNotContains(resp_admin_dosen, 'skpLoaderUntil')

        # PejabatPenilaiSKP list tidak menjalankan COUNT(*) ganda (+1 query terindeks notifikasi)
        with CaptureQueriesContext(connection) as pejabat_queries:
            resp_pejabat = self.client.get(reverse('admin:skp_pejabatpenilaiskp_changelist'))
        self.assertEqual(resp_pejabat.status_code, 200)
        self.assertLessEqual(len(pejabat_queries), 4)

        resp_admin_user = self.client.get(reverse('admin:auth_user_changelist'))
        self.assertEqual(resp_admin_user.status_code, 200)
        self.assertContains(resp_admin_user, 'skp-badge-maroon')
        self.assertNotContains(resp_admin_user, 'icon-yes.svg')
        self.assertNotContains(resp_admin_user, 'id="changelist-filter"')

        # Audit global: seluruh halaman list & form admin bebas angka sortpriority, bebas teks aksi ganda,
        # bebas <img /static/admin/img/>, dan memuat favicon logo Nusa Putra
        for admin_list_url in (
            reverse('admin:skp_dosen_changelist'),
            reverse('admin:skp_periodeskp_changelist'),
            reverse('admin:skp_kegiatandosen_changelist'),
            reverse('admin:skp_pejabatpenilaiskp_changelist'),
            reverse('admin:skp_dokumenskp_changelist'),
            reverse('admin:auth_user_changelist'),
        ):
            r_list = self.client.get(admin_list_url)
            self.assertEqual(r_list.status_code, 200)
            self.assertContains(r_list, reverse('logo_icon_png'))
            self.assertNotContains(r_list, 'class="sortpriority"')
            self.assertNotContains(r_list, 'class="sortoptions"')
            self.assertNotContains(r_list, 'class="question hidden"')
            self.assertNotContains(r_list, 'icon-yes.svg')
            self.assertNotContains(r_list, 'search.svg')

        resp_periode_add = self.client.get(reverse('admin:skp_periodeskp_add'))
        self.assertEqual(resp_periode_add.status_code, 200)
        self.assertContains(resp_periode_add, self.dosen_a.nama_lengkap)
        self.assertContains(resp_periode_add, 'type="date"')
        self.assertContains(resp_periode_add, 'skp-combobox')
        self.assertNotContains(resp_periode_add, 'admin-autocomplete')
        self.assertNotContains(resp_periode_add, '/static/admin/js/')
        self.assertNotContains(resp_periode_add, 'icon-addlink.svg')
        self.assertNotContains(resp_periode_add, 'icon-changelink.svg')

        # Tambah periode SKP custom untuk dosen_a melalui halaman admin
        resp_periode_create = self.client.post(
            reverse('admin:skp_periodeskp_add'),
            {
                'dosen': self.dosen_a.id,
                'nama_periode': 'Periode Custom Admin',
                'tahun': '2026',
                'tanggal_mulai': '2026-02-10',
                'tanggal_selesai': '2026-08-20',
                'status': 'DIBUKA',
            },
        )
        self.assertRedirects(resp_periode_create, reverse('admin:skp_periodeskp_changelist'))
        self.assertTrue(
            PeriodeSKP.objects.filter(
                dosen=self.dosen_a,
                nama_periode='Periode Custom Admin',
                tanggal_mulai=date(2026, 2, 10),
                tanggal_selesai=date(2026, 8, 20),
            ).exists()
        )

    def test_dashboard_meringkas_jumlah_kegiatan_dalam_satu_query(self):
        periode = PeriodeSKP.objects.get(dosen=self.dosen_b, tahun=2025)
        periode.status = 'DIBUKA'
        periode.save(update_fields=['status'])
        for kategori, _ in KegiatanDosen.KATEGORI_CHOICES:
            KegiatanDosen.objects.create(
                dosen=self.dosen_b,
                periode=periode,
                kategori=kategori,
                judul_kegiatan=f'Kegiatan {kategori}',
            )
        self.client.force_login(self.user_b)

        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(reverse('dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['jumlah_kegiatan'], 4)
        self.assertEqual(
            {item['kode']: item['jumlah'] for item in response.context['ringkasan']},
            {kategori: 1 for kategori, _ in KegiatanDosen.KATEGORI_CHOICES},
        )
        activity_count_queries = [
            query for query in queries
            if 'COUNT(' in query['sql'].upper()
            and 'SKP_KEGIATANDOSEN' in query['sql'].upper()
        ]
        self.assertEqual(len(activity_count_queries), 1)
        # Total seluruh query pada halaman dashboard user maksimal 5 (auth+dosen, periode, agregasi+dokumen, berita, notifikasi)
        self.assertLessEqual(len(queries), 5)

    def test_request_dashboard_tidak_menyimpan_ulang_session(self):
        self.client.force_login(self.user_b)

        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(reverse('dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            any(
                'UPDATE "DJANGO_SESSION"' in query['sql'].upper()
                for query in queries
            )
        )

    def test_visibilitas_status_periode_dan_hapus_periode_oleh_admin(self):
        User.objects.create_superuser(
            username='admin_periode',
            email='admin_periode@nusaputra.ac.id',
            password='AdminPassword#2026',
        )
        # Periode untuk dosen_b: 2025 (DIBUKA), 2026 (DITUTUP), dan tambah 2024 (DRAFT)
        p_2025 = PeriodeSKP.objects.get(dosen=self.dosen_b, tahun=2025)
        p_2025.nama_periode = 'Periode Dibuka 2025'
        p_2025.status = 'DIBUKA'
        p_2025.save()

        p_2026 = PeriodeSKP.objects.get(dosen=self.dosen_b, tahun=2026)
        p_2026.nama_periode = 'Periode Ditutup 2026'
        p_2026.status = 'DITUTUP'
        p_2026.save()

        p_draft = PeriodeSKP.objects.create(
            dosen=self.dosen_b,
            nama_periode='Periode Draft Rahasia',
            tahun=2024,
            tanggal_mulai=date(2024, 1, 1),
            tanggal_selesai=date(2024, 12, 31),
            status='DRAFT',
        )

        keg_2025 = KegiatanDosen.objects.create(
            dosen=self.dosen_b,
            periode=p_2025,
            kategori='PENGAJARAN',
            kelompok_hasil='UTAMA',
            judul_kegiatan='Kuliah Dibuka',
            uraian_kegiatan='Uraian',
        )
        KegiatanDosen.objects.create(
            dosen=self.dosen_b,
            periode=p_2026,
            kategori='PENGAJARAN',
            kelompok_hasil='UTAMA',
            judul_kegiatan='Kuliah Ditutup',
            uraian_kegiatan='Uraian',
        )

        # Login sebagai dosen_b: hanya DIBUKA dan DITUTUP yang tampil, DRAFT tersembunyi (404)
        self.client.post(
            reverse('login'),
            {'identifier': '0120200002', 'password': 'PasswordAman99!'},
        )
        resp_dash = self.client.get(reverse('dashboard'))
        self.assertContains(resp_dash, 'Periode Dibuka 2025')
        self.assertContains(resp_dash, 'Periode Ditutup 2026')
        self.assertNotContains(resp_dash, 'Periode Draft Rahasia')

        resp_per = self.client.get(reverse('periode_skp'))
        self.assertContains(resp_per, 'Periode Dibuka 2025')
        self.assertContains(resp_per, 'Periode Ditutup 2026')
        self.assertNotContains(resp_per, 'Periode Draft Rahasia')

        self.assertEqual(
            self.client.get(reverse('rekap_skp', args=[p_draft.id])).status_code,
            404,
        )

        # Periode DITUTUP tidak dapat ditambah kegiatan
        resp_add_closed = self.client.post(
            reverse('daftar_kegiatan', args=[p_2026.id, 'pengajaran']),
            {
                'kategori': 'PENGAJARAN',
                'kelompok_hasil': 'UTAMA',
                'judul_kegiatan': 'Harus Ditolak',
                'uraian_kegiatan': 'Tidak boleh masuk',
            },
        )
        self.assertRedirects(
            resp_add_closed,
            reverse('daftar_kegiatan', args=[p_2026.id, 'pengajaran']),
        )
        self.assertFalse(KegiatanDosen.objects.filter(judul_kegiatan='Harus Ditolak').exists())

        # Login admin di /admin/: semua 3 status terlihat & admin dapat menghapus periode beserta kegiatannya
        self.client.post(
            '/admin/login/',
            {'username': 'admin_periode', 'password': 'AdminPassword#2026', 'next': '/admin/'},
        )
        resp_admin_list = self.client.get(reverse('admin:skp_periodeskp_changelist'))
        self.assertEqual(resp_admin_list.status_code, 200)
        self.assertContains(resp_admin_list, 'Periode Dibuka 2025')
        self.assertContains(resp_admin_list, 'Periode Ditutup 2026')
        self.assertContains(resp_admin_list, 'Periode Draft Rahasia')

        # Hapus periode DIBUKA (yang memiliki kegiatan) lewat admin
        resp_admin_del = self.client.post(
            reverse('admin:skp_periodeskp_delete', args=[p_2025.id]),
            {'post': 'yes'},
        )
        self.assertRedirects(resp_admin_del, reverse('admin:skp_periodeskp_changelist'))
        self.assertFalse(PeriodeSKP.objects.filter(pk=p_2025.id).exists())
        self.assertFalse(KegiatanDosen.objects.filter(pk=keg_2025.id).exists())

        # Pastikan di halaman user, periode yang dihapus TIDAK muncul kembali
        resp_dash_after = self.client.get(reverse('dashboard'))
        self.assertNotContains(resp_dash_after, 'Periode Dibuka 2025')
        self.assertContains(resp_dash_after, 'Periode Ditutup 2026')
        self.assertEqual(PeriodeSKP.objects.filter(dosen=self.dosen_b, tahun=2025).count(), 0)


class JADEcosystemTests(TestCase):
    """Pengujian lengkap modul JAD Lektor ke atas, Ekosistem Asisten Ahli (4 akun), & Visualisasi Pie Chart."""

    def setUp(self):
        self._media_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._media_dir.cleanup)
        storage_override = override_settings(
            MEDIA_ROOT=self._media_dir.name,
            STORAGES={
                'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
                'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
            },
        )
        storage_override.enable()
        self.addCleanup(storage_override.disable)

        self.user_dosen = User.objects.create_user(username='0405029503', password='PasswordAman99!')
        self.dosen_lektor = Dosen.objects.create(
            nama_lengkap='Firman Mutaqin, S.Ds., M.Ds',
            nidn='0405029503',
            nuptk='0537773674130242',
            homebase_prodi='Desain Komunikasi Visual',
            fakultas='Teknik Komputer dan Desain',
            pangkat_golongan='Penata Muda Tk. I, III/b',
            jabatan_fungsional='Asisten Ahli',
            tmt=date(2020, 1, 1),  # TMT SKP
            tmt_jabatan_fungsional=date(2023, 1, 1),  # TMT JAD (sudah > 2 tahun)
            pendidikan_tertinggi='Magister (S2)',
            tempat_lahir='Bandung',
            tanggal_lahir=date(1995, 2, 5),
            bidang_ilmu='Desain Produk dan Material',
            user=self.user_dosen,
            wajib_ganti_password=False,
        )

        self.user_tp = User.objects.create_user(username='5748762663231082', password='PasswordAman99!')
        self.dosen_tp = Dosen.objects.create(
            nama_lengkap='Irni Resmi Apriyanti, S.Ds., M.Ds',
            nuptk='5748762663231082',
            jenis_kelamin='Perempuan',
            tempat_lahir='Bandung',
            tanggal_lahir=date(1984, 4, 16),
            pendidikan_tertinggi='S-2 Desain',
            tahun_lulus_tertinggi='2012',
            homebase_prodi='Desain Komunikasi Visual',
            fakultas='Teknik, Komputer, dan Desain',
            jabatan_fungsional='Tenaga Pengajar',
            tmt_jabatan_fungsional=None,
            user=self.user_tp,
            wajib_ganti_password=False,
        )

        # Akun Tim Penilai AA non-admin (mis. Dede Sukmawan)
        self.user_penilai = User.objects.create_user(username='0405119501', password='PasswordAman99!')
        self.dosen_penilai = Dosen.objects.create(
            nama_lengkap='Dede Sukmawan, S.Kom., M.Kom',
            nidn='0405119501',
            jabatan_fungsional='Lektor',
            tmt_jabatan_fungsional=date(2025, 12, 1),
            is_tim_penilai_aa=True,
            user=self.user_penilai,
            wajib_ganti_password=False,
        )

        self.admin_user = User.objects.create_superuser(
            username='admin_jad',
            email='admin_jad@nusaputra.ac.id',
            password='AdminPassword#2026',
        )

    def test_aturan_pengingat_2_tahun_dan_pemisahan_tmt_skp(self):
        info = self.dosen_lektor.info_kenaikan_jad
        self.assertEqual(info['status_kode'], 'MEMENUHI')
        self.assertEqual(info['jabatan_berikutnya'], 'Lektor')
        self.assertEqual(info['target_tanggal'], date(2025, 1, 1))
        # Pastikan TMT SKP tetap terpisah
        self.assertEqual(self.dosen_lektor.tmt, date(2020, 1, 1))
        self.assertEqual(self.dosen_lektor.tmt_jabatan_fungsional, date(2023, 1, 1))

        info_tp = self.dosen_tp.info_kenaikan_jad
        self.assertEqual(info_tp['status_kode'], 'BELUM_ADA_TMT')
        self.assertEqual(info_tp['jabatan_saat_ini'], 'Tenaga Pengajar')
        self.assertEqual(info_tp['jabatan_berikutnya'], 'Asisten Ahli')

    def test_generate_6_dokumen_word_lektor_ke_atas_dan_zip(self):
        from skp.jad_docx_generator import LEKTOR_DOC_CODES
        from skp.models import DokumenJAD, KaryaIlmiahJAD, PengajuanJAD

        pengajuan = PengajuanJAD.objects.create(
            dosen=self.dosen_lektor,
            jalur='LEKTOR_KE_ATAS',
            jabatan_asal='Asisten Ahli',
            jabatan_tujuan='Lektor',
            bidang_ilmu='Desain Produk dan Material',
            fakultas='Teknik Komputer dan Desain',
            prodi='Desain Komunikasi Visual',
            tanggal_ba_komite=date(2026, 11, 24),
            tanggal_pakta_keabsahan=date(2026, 11, 24),
            tanggal_pakta_validasi=date(2026, 11, 24),
            tanggal_ba_senat=date(2026, 11, 24),
            tanggal_surat_pengantar=date(2026, 11, 24),
            tanggal_pernyataan_pimpinan=date(2026, 11, 24),
            nomor_ba_komite='001/BA-K/NPU/XI/2026',
            nomor_surat_pengantar='002/Spn/NPU/XI/2026',
        )
        KaryaIlmiahJAD.objects.create(
            pengajuan=pengajuan,
            jenis_karya='Jurnal Nasional Sinta 4',
            judul='Perancangan UI/UX VIREKA AI Sebagai Media Pendamping Persiapan Pendaftaran Kekayaan Intelektual',
            identitas_karya='Journal of Language, Literature, and Arts, 6(10), 19 November 2026',
            tautan='https://citeus.um.ac.id/jolla/vol6/iss10/8/',
        )

        self.client.force_login(self.user_dosen)
        for code in LEKTOR_DOC_CODES:
            resp = self.client.post(reverse('jad_generate_doc', args=[pengajuan.id, code]))
            self.assertEqual(resp.status_code, 200, f'Gagal generate {code}')
            doc = Document(io.BytesIO(resp.content))
            full_text = '\n'.join(p.text for p in doc.paragraphs)
            for t in doc.tables:
                for row in t.rows:
                    for c in row.cells:
                        full_text += '\n' + c.text
            self.assertIn('Firman Mutaqin', full_text)
            if code == 'BA_SENAT':
                self.assertIn('Selasa Dua Puluh Empat November 2026', full_text)
                self.assertIn('Prof. Dr. Ir. H. Koesmawan', full_text)
            if code == 'BA_KOMITE':
                self.assertIn('Muhamad Muslih', full_text)

        self.assertEqual(DokumenJAD.objects.filter(pengajuan=pengajuan).count(), 6)

        resp_zip = self.client.post(reverse('jad_generate_bundle', args=[pengajuan.id, 'lektor']))
        self.assertEqual(resp_zip.status_code, 200)
        self.assertEqual(resp_zip['Content-Type'], 'application/zip')

    def test_ekosistem_asisten_ahli_4_akun_dan_4_dokumen_word(self):
        from decimal import Decimal
        from skp.jad_docx_generator import AA_DOC_CODES
        from skp.models import ItemKonversiKinerjaAA, ItemPAKPrestasiAA, PengajuanJAD

        pengajuan = PengajuanJAD.objects.create(
            dosen=self.dosen_tp,
            jalur='ASISTEN_AHLI',
            jabatan_asal='Tenaga Pengajar',
            jabatan_tujuan='Asisten Ahli',
            bidang_ilmu='Studi Visual',
            fakultas='Teknik, Komputer, dan Desain',
            prodi='Desain Komunikasi Visual',
            status='DRAFT',
            link_drive_ba_komite='https://drive.google.com/file/d/ba-komite/view',
            link_drive_pakta_keabsahan='https://drive.google.com/file/d/pakta-keabsahan/view',
            link_drive_pakta_validasi='https://drive.google.com/file/d/pakta-validasi/view',
            link_drive_ba_senat='https://drive.google.com/file/d/ba-senat/view',
            link_drive_surat_pengantar='https://drive.google.com/file/d/surat-pengantar/view',
            link_drive_pernyataan_pimpinan='https://drive.google.com/file/d/pernyataan-pimpinan/view',
            link_drive_skp='https://drive.google.com/file/d/skp-2026/view',
        )

        # Dosen mengajukan AA
        self.client.force_login(self.user_tp)
        resp_sub = self.client.post(reverse('jad_submit_aa', args=[pengajuan.id]))
        self.assertRedirects(resp_sub, reverse('jad_detail', args=[pengajuan.id]))
        pengajuan.refresh_from_db()
        self.assertEqual(pengajuan.status, 'DIAJUKAN')

        # Dosen biasa tidak boleh buka panel AA atau visualisasi
        self.assertRedirects(self.client.get(reverse('jad_panel_aa')), reverse('jad_list'))
        self.assertRedirects(self.client.get(reverse('jad_visualisasi')), reverse('dashboard'))

        # Tim Penilai AA (salah satu dari 4 akun) mengakses panel & menilai hingga SK Terbit
        self.client.force_login(self.user_penilai)
        self.assertEqual(self.client.get(reverse('jad_panel_aa')).status_code, 200)
        self.assertEqual(self.client.get(reverse('jad_visualisasi')).status_code, 200)

        resp_nilai = self.client.post(
            reverse('jad_nilai_aa', args=[pengajuan.id]),
            {
                'status': 'SK_TERBIT',
                'catatan_penilai': 'Disetujui penuh dan diterbitkan SK Asisten Ahli.',
                'masa_kerja_jabatan': '0 Bulan 0 Tahun',
                'periode_konversi': '01 Januari 2025 s.d. 01 Desember 2025',
                'masa_penilaian_ak': '02 September 2024 s/d 31 Mei 2026',
                'proporsi_penelitian_aa': '20.83%',
                'kesimpulan_pak_prestasi': 'Memenuhi proporsi AK Penelitian',
                'ak_pendidikan_formal': '150.00',
                'ak_minimal_jenjang': '150.00',
                'nomor_konversi_ak': '',
                'nomor_pak_kumulatif': '002/PAK-JAD/NPU/VI/2026',
                'nomor_sk_rektor': '',
                'nomor_ba_senat': '016/BA-SENAT/NPU/VI/2026',
                'tanggal_pak_prestasi': '2026-06-07',
                'tanggal_konversi_ak': '2026-06-07',
                'tanggal_akumulasi_ak': '2026-06-20',
                'tanggal_sk_rektor': '2026-06-07',
                'tanggal_ba_senat': '2026-06-02',
                'tmt_sk_aa': '2026-07-01',
                'sinkron_profil_sk': 'on',
                'pak-TOTAL_FORMS': '1',
                'pak-INITIAL_FORMS': '0',
                'pak-MIN_NUM_FORMS': '0',
                'pak-MAX_NUM_FORMS': '1000',
                'pak-0-tahun': '2025',
                'pak-0-batasan_ak': '27.50',
                'pak-0-ak_prestasi': '31.25',
                'pak-0-keterangan': 'Sesuai dalam Batasan AK',
                'konv-TOTAL_FORMS': '1',
                'konv-INITIAL_FORMS': '0',
                'konv-MIN_NUM_FORMS': '0',
                'konv-MAX_NUM_FORMS': '1000',
                'konv-0-predikat': 'Baik Sekali',
                'konv-0-prosentase': '150%',
                'konv-0-koefisien': '12.50',
                'konv-0-angka_kredit': '31.25',
            },
        )
        self.assertRedirects(resp_nilai, reverse('jad_nilai_aa', args=[pengajuan.id]))

        pengajuan.refresh_from_db()
        self.dosen_tp.refresh_from_db()
        self.assertEqual(pengajuan.status, 'SK_TERBIT')
        self.assertEqual(pengajuan.total_ak_prestasi, Decimal('31.25'))
        self.assertEqual(pengajuan.total_ak_konversi, Decimal('31.25'))
        self.assertEqual(pengajuan.total_ak_kumulatif, Decimal('212.50'))
        self.assertEqual(pengajuan.kelebihan_ak, Decimal('62.50'))
        # Profil dosen otomatis naik ke Asisten Ahli & TMT JAD terisi!
        self.assertEqual(self.dosen_tp.jabatan_fungsional, 'Asisten Ahli')
        self.assertEqual(self.dosen_tp.tmt_jabatan_fungsional, date(2026, 7, 1))

        # Tim Penilai AA (salah satu dari 4 akun khusus) BOLEH mengakses & mengunduh 4 dokumen penilaian & SK AA
        r_det_penilai = self.client.get(reverse('jad_detail', args=[pengajuan.id]))
        self.assertEqual(r_det_penilai.status_code, 200)
        self.assertContains(r_det_penilai, 'Dokumen Penetapan &amp; SK Asisten Ahli')

        for code in AA_DOC_CODES:
            r_doc = self.client.post(reverse('jad_generate_doc', args=[pengajuan.id, code]))
            self.assertEqual(r_doc.status_code, 200, f'Gagal generate {code}')
            doc = Document(io.BytesIO(r_doc.content))
            full_text = '\n'.join(p.text for p in doc.paragraphs)
            for t in doc.tables:
                for row in t.rows:
                    for c in row.cells:
                        full_text += '\n' + c.text
            self.assertIn('Irni Resmi Apriyanti', full_text)
            if code == 'AA_AKUMULASI_AK':
                self.assertIn('JABATAN FUNGSIONAL ASISTEN AHLI', full_text)
                self.assertIn('212.50', full_text)
            if code == 'AA_SK_REKTOR':
                self.assertIn('Saudari Irni Resmi Apriyanti', full_text)
                self.assertIn('01 Juli 2026', full_text)

        # Akun Admin (bagian dari 4 akun khusus) juga dapat mengakses & mengunduh 4 dokumen penilaian & SK AA
        self.client.post(
            '/admin/login/',
            {'username': 'admin_jad', 'password': 'AdminPassword#2026', 'next': '/admin/'},
        )
        r_det_admin = self.client.get(reverse('admin_jad_detail', args=[pengajuan.id]))
        self.assertEqual(r_det_admin.status_code, 200)
        self.assertContains(r_det_admin, 'Dokumen Penetapan &amp; SK Asisten Ahli')
        r_bundle_admin = self.client.post(reverse('admin_jad_generate_bundle', args=[pengajuan.id, 'aa']))
        self.assertEqual(r_bundle_admin.status_code, 200)
        self.assertEqual(r_bundle_admin['Content-Type'], 'application/zip')

        # Dosen pengusul (di luar 4 akun khusus) TIDAK boleh akses/unduh 4 dokumen penilaian & SK AA, bahkan setelah SK_TERBIT
        from skp.models import DokumenJAD
        dok_sk = DokumenJAD.objects.filter(pengajuan=pengajuan, jenis_dokumen='AA_SK_REKTOR').first()
        self.assertIsNotNone(dok_sk)
        self.client.force_login(self.user_tp)
        r_det_tp = self.client.get(reverse('jad_detail', args=[pengajuan.id]))
        self.assertEqual(r_det_tp.status_code, 200)
        self.assertNotContains(r_det_tp, 'Dokumen Penetapan &amp; SK Asisten Ahli')
        self.assertRedirects(
            self.client.post(reverse('jad_generate_doc', args=[pengajuan.id, 'AA_SK_REKTOR'])),
            reverse('jad_detail', args=[pengajuan.id]),
        )
        self.assertRedirects(
            self.client.post(reverse('jad_generate_bundle', args=[pengajuan.id, 'aa'])),
            reverse('jad_detail', args=[pengajuan.id]),
        )
        self.assertEqual(self.client.get(reverse('jad_unduh_arsip', args=[dok_sk.id])).status_code, 404)
        r_riwayat = self.client.get(reverse('riwayat_dokumen'))
        self.assertEqual(r_riwayat.status_code, 200)
        self.assertNotContains(r_riwayat, 'SK Rektor Pengangkatan Pertama Asisten Ahli')

    def test_admin_visualisasi_pie_chart_dan_panel_aa_terpisah_sesi(self):
        self.client.post(
            '/admin/login/',
            {'username': 'admin_jad', 'password': 'AdminPassword#2026', 'next': '/admin/'},
        )
        r_vis = self.client.get(reverse('admin_jad_visualisasi'))
        self.assertEqual(r_vis.status_code, 200)
        self.assertContains(r_vis, 'jadPieChart')
        self.assertContains(r_vis, 'Asisten Ahli')
        self.assertContains(r_vis, 'Tenaga Pengajar')

        r_panel = self.client.get(reverse('admin_jad_panel_aa'))
        self.assertEqual(r_panel.status_code, 200)
        self.assertContains(r_panel, 'Panel Validator')
        for rank in ('Asisten Ahli', 'Lektor', 'Lektor Kepala', 'Profesor/Guru Besar'):
            self.assertContains(r_panel, rank)

        # Halaman Pengajuan JAD dosen menampilkan seluruh 4 jenjang (Asisten Ahli hingga Profesor/Guru Besar)
        self.client.force_login(self.user_dosen)
        r_list = self.client.get(reverse('jad_list'))
        self.assertEqual(r_list.status_code, 200)
        for rank in ('Asisten Ahli', 'Lektor', 'Lektor Kepala', 'Profesor/Guru Besar'):
            self.assertContains(r_list, rank)

        r_gb = self.client.get(reverse('jad_create') + '?jalur=LEKTOR_KE_ATAS&tujuan=Profesor%2FGuru+Besar')
        self.assertEqual(r_gb.status_code, 200)
        self.assertEqual(r_gb.context['form'].fields['jabatan_tujuan'].initial, 'Profesor/Guru Besar')
        self.assertEqual(r_gb.context['form'].fields['jalur'].initial, 'LEKTOR_KE_ATAS')

    def test_keamanan_logout_no_cache_dan_wajib_login_ulang(self):
        # 1. Login dosen & cek header anti-cache + bfcache guard
        self.client.force_login(self.user_dosen)
        r_dash = self.client.get(reverse('dashboard'))
        self.assertEqual(r_dash.status_code, 200)
        self.assertIn('no-store', r_dash['Cache-Control'])
        self.assertEqual(r_dash['Pragma'], 'no-cache')
        self.assertEqual(r_dash['Expires'], '0')
        self.assertContains(r_dash, 'back_forward')

        # 2. Logout dosen -> wajib login ulang saat akses dashboard atau JAD
        r_out = self.client.post(reverse('logout'))
        self.assertRedirects(r_out, reverse('login'))
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 302)
        self.assertEqual(self.client.get(reverse('jad_list')).status_code, 302)

        # 3. Login dosen + login admin bersamaan; saat admin logout, mendarat di login (tidak mental ke dashboard dosen)
        self.client.force_login(self.user_dosen)
        self.client.post(
            '/admin/login/',
            {'username': 'admin_jad', 'password': 'AdminPassword#2026', 'next': '/admin/'},
        )
        r_admin = self.client.get('/admin/')
        self.assertEqual(r_admin.status_code, 200)
        self.assertIn('no-store', r_admin['Cache-Control'])

        r_admin_out = self.client.post(
            reverse('admin:logout'),
            {'next': f"{reverse('login')}?logged_out=1"},
        )
        self.assertEqual(r_admin_out.status_code, 302)
        r_login_after = self.client.get(r_admin_out['Location'])
        self.assertEqual(r_login_after.status_code, 200)
        self.assertContains(r_login_after, 'Portal Login Dosen')

        # Akses /admin/ dan /admin/jad/ setelah admin logout wajib login ulang
        self.assertEqual(self.client.get('/admin/').status_code, 302)
        self.assertEqual(self.client.get(reverse('admin_jad_panel_aa')).status_code, 302)

        # 4. Aset statis publik tetap immutable (tidak tertimpa no-store)
        r_fav = self.client.get('/favicon.ico')
        self.assertEqual(r_fav.status_code, 200)
        self.assertIn('immutable', r_fav['Cache-Control'])

    def test_jenjang_aktif_sesuai_jad_terakhir_dosen_opsi_a(self):
        # Cek semua 5 jenjang baku & normalisasi Profesor / Guru Besar -> Profesor/Guru Besar (Opsi A)
        expected_map = {
            'Tenaga Pengajar': ['Asisten Ahli', 'Lektor', 'Lektor Kepala', 'Profesor/Guru Besar'],
            'Asisten Ahli': ['Lektor', 'Lektor Kepala', 'Profesor/Guru Besar'],
            'Lektor': ['Lektor Kepala', 'Profesor/Guru Besar'],
            'Lektor Kepala': ['Profesor/Guru Besar'],
            'Guru Besar': [],
            'Profesor': [],
            'Profesor/Guru Besar': [],
        }
        for current_rank, expected_active in expected_map.items():
            self.dosen_lektor.jabatan_fungsional = current_rank
            self.assertEqual(self.dosen_lektor.jenjang_tujuan_tersedia, expected_active)
        self.assertEqual(Dosen.normalisasi_jabatan('Guru Besar'), 'Profesor/Guru Besar')
        self.assertEqual(Dosen.normalisasi_jabatan('Profesor'), 'Profesor/Guru Besar')

        # Uji kasus Dosen Lektor Kepala -> tidak punya halaman Pengajuan (redirect ke Pembuatan Dokumen),
        # dan di Pembuatan Dokumen hanya Profesor/Guru Besar yang aktif
        self.dosen_lektor.jabatan_fungsional = 'Lektor Kepala'
        self.dosen_lektor.save(update_fields=['jabatan_fungsional'])
        self.client.force_login(self.user_dosen)

        self.assertRedirects(self.client.get(reverse('jad_list')), reverse('pembuatan_dokumen'))
        r_dash_lk = self.client.get(reverse('dashboard'))
        self.assertNotContains(r_dash_lk, 'Pengajuan Asisten Ahli')

        r_doc = self.client.get(reverse('pembuatan_dokumen'))
        self.assertEqual(r_doc.status_code, 200)
        cards = {c['nama']: c['aktif'] for c in r_doc.context['jenjang_cards']}
        self.assertEqual(cards, {
            'Asisten Ahli': False,
            'Lektor': False,
            'Lektor Kepala': False,
            'Profesor/Guru Besar': True,
        })

        # Akses URL langsung ke jenjang yang sudah dilalui (mis. Lektor atau Asisten Ahli) ditolak & redirect ke pembuatan_dokumen
        self.assertRedirects(
            self.client.get(reverse('jad_create') + '?jalur=LEKTOR_KE_ATAS&tujuan=Lektor'),
            reverse('pembuatan_dokumen'),
        )
        self.assertRedirects(
            self.client.get(reverse('jad_create') + '?jalur=ASISTEN_AHLI&tujuan=Asisten+Ahli'),
            reverse('pembuatan_dokumen'),
        )

        # Akses ke Profesor/Guru Besar diizinkan & pilihan dropdown form hanya berisi Profesor/Guru Besar
        r_gb = self.client.get(reverse('jad_create') + '?jalur=LEKTOR_KE_ATAS&tujuan=Profesor%2FGuru+Besar')
        self.assertEqual(r_gb.status_code, 200)
        choices = [c[0] for c in r_gb.context['form'].fields['jabatan_tujuan'].choices]
        self.assertEqual(choices, ['Profesor/Guru Besar'])

        # Uji POST paksa ke jenjang lebih rendah ('Lektor') ditolak validasi form
        r_post_bad = self.client.post(
            reverse('jad_create'),
            {
                'jalur': 'LEKTOR_KE_ATAS',
                'jabatan_asal': 'Lektor Kepala',
                'jabatan_tujuan': 'Lektor',
                'bidang_ilmu': 'Desain',
                'nama_lengkap': self.dosen_lektor.nama_lengkap,
                'karya-TOTAL_FORMS': '1',
                'karya-INITIAL_FORMS': '0',
                'karya-MIN_NUM_FORMS': '0',
                'karya-MAX_NUM_FORMS': '1000',
            },
        )
        self.assertEqual(r_post_bad.status_code, 200)
        self.assertTrue(r_post_bad.context['form'].errors)

        # Uji Dosen Profesor/Guru Besar -> tidak bisa buat pengajuan baru (redirect ke pembuatan_dokumen)
        self.dosen_lektor.jabatan_fungsional = 'Profesor/Guru Besar'
        self.dosen_lektor.save(update_fields=['jabatan_fungsional'])
        self.assertRedirects(self.client.get(reverse('jad_create')), reverse('pembuatan_dokumen'))

        # Uji Dosen Tenaga Pengajar -> punya halaman Pengajuan Asisten Ahli (tanpa kartu Lektor/Lektor Kepala/Profesor)
        self.client.force_login(self.user_tp)
        r_aa_list = self.client.get(reverse('jad_list'))
        self.assertEqual(r_aa_list.status_code, 200)
        self.assertContains(r_aa_list, 'Pengajuan Asisten Ahli')
        self.assertNotContains(r_aa_list, 'Buat Draft →')

    def test_status_5_tahap_dan_upload_sk_aa_pdf_admin_untuk_user(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from skp.models import PengajuanJAD

        # 1. Pastikan pilihan status persis 5 tahap berurutan
        self.assertEqual(
            PengajuanJAD.STATUS_CHOICES,
            [
                ('DRAFT', 'Draft'),
                ('DIAJUKAN', 'Diajukan'),
                ('REVISI', 'Revisi'),
                ('DISETUJUI', 'Disetujui'),
                ('SK_TERBIT', 'SK Terbit'),
            ],
        )

        pengajuan = PengajuanJAD.objects.create(
            dosen=self.dosen_tp,
            jalur='ASISTEN_AHLI',
            jabatan_asal='Tenaga Pengajar',
            jabatan_tujuan='Asisten Ahli',
            bidang_ilmu='Studi Visual',
            status='DIAJUKAN',
        )

        # 2. Penilai non-admin TIDAK melihat kolom Link Drive SK AA
        self.client.force_login(self.user_penilai)
        r_nilai_penilai = self.client.get(reverse('jad_nilai_aa', args=[pengajuan.id]))
        self.assertEqual(r_nilai_penilai.status_code, 200)
        self.assertNotContains(r_nilai_penilai, 'name="link_drive_sk_aa"')

        # 3. Admin melihat kolom Link Google Drive SK AA & validasi URL bekerja
        self.client.post(
            '/admin/login/',
            {'username': 'admin_jad', 'password': 'AdminPassword#2026', 'next': '/admin/'},
        )
        r_nilai_admin = self.client.get(reverse('admin_jad_nilai_aa', args=[pengajuan.id]))
        self.assertEqual(r_nilai_admin.status_code, 200)
        self.assertContains(r_nilai_admin, 'name="link_drive_sk_aa"')

        base_payload = {
            'status': 'DISETUJUI',
            'catatan_penilai': 'Disetujui, menunggu terbit SK.',
            'masa_kerja_jabatan': '0 Bulan 0 Tahun',
            'ak_pendidikan_formal': '150.00',
            'ak_minimal_jenjang': '150.00',
            'pak-TOTAL_FORMS': '0',
            'pak-INITIAL_FORMS': '0',
            'pak-MIN_NUM_FORMS': '0',
            'pak-MAX_NUM_FORMS': '1000',
            'konv-TOTAL_FORMS': '0',
            'konv-INITIAL_FORMS': '0',
            'konv-MIN_NUM_FORMS': '0',
            'konv-MAX_NUM_FORMS': '1000',
        }

        # Link tidak valid ditolak
        r_bad_url = self.client.post(
            reverse('admin_jad_nilai_aa', args=[pengajuan.id]),
            {**base_payload, 'link_drive_sk_aa': 'bukan-link-valid'},
        )
        self.assertEqual(r_bad_url.status_code, 200)
        self.assertIn('link_drive_sk_aa', r_bad_url.context['form'].errors)

        # Simpan Link Google Drive SK AA saat status masih DISETUJUI -> tersimpan, Admin bisa buka, tapi USER BELUM bisa lihat/akses
        sk_drive_url = 'https://drive.google.com/file/d/SK_AA_RESMI_2026/view'
        r_ok = self.client.post(
            reverse('admin_jad_nilai_aa', args=[pengajuan.id]),
            {**base_payload, 'link_drive_sk_aa': sk_drive_url},
        )
        self.assertRedirects(r_ok, reverse('admin_jad_nilai_aa', args=[pengajuan.id]))
        pengajuan.refresh_from_db()
        self.assertEqual(pengajuan.link_drive_sk_aa, sk_drive_url)

        # Admin tetap bisa membuka link SK kapan saja
        r_adm_dl = self.client.get(reverse('admin_jad_unduh_sk_aa_pdf', args=[pengajuan.id]))
        self.assertEqual(r_adm_dl.status_code, 302)
        self.assertEqual(r_adm_dl['Location'], sk_drive_url)

        # User (dosen pengusul) BELUM boleh lihat/akses saat status DISETUJUI
        self.client.force_login(self.user_tp)
        r_det_before = self.client.get(reverse('jad_detail', args=[pengajuan.id]))
        self.assertEqual(r_det_before.status_code, 200)
        self.assertNotContains(r_det_before, 'Buka SK Asisten Ahli (Google Drive)')
        self.assertContains(r_det_before, '1. Draft')
        self.assertContains(r_det_before, '3. Revisi')
        self.assertContains(r_det_before, '5. SK Terbit')
        self.assertEqual(self.client.get(reverse('jad_unduh_sk_aa_pdf', args=[pengajuan.id])).status_code, 404)

        # 4. Setelah status diubah ke SK_TERBIT -> user langsung melihat & bisa membuka Link Google Drive SK AA
        pengajuan.status = 'SK_TERBIT'
        pengajuan.save(update_fields=['status'])

        r_det_after = self.client.get(reverse('jad_detail', args=[pengajuan.id]))
        self.assertEqual(r_det_after.status_code, 200)
        self.assertContains(r_det_after, 'Buka SK Asisten Ahli (Google Drive)')
        self.assertContains(r_det_after, sk_drive_url)

        r_list_after = self.client.get(reverse('jad_list'))
        self.assertContains(r_list_after, 'SK AA')

        r_usr_dl = self.client.get(reverse('jad_unduh_sk_aa_pdf', args=[pengajuan.id]))
        self.assertEqual(r_usr_dl.status_code, 302)
        self.assertEqual(r_usr_dl['Location'], sk_drive_url)

    def test_kategori_pelaksanaan_pengabdian_dan_penunjang_skp(self):
        from skp.docx_generator import generate_skp_docx

        periode = PeriodeSKP.objects.create(
            dosen=self.dosen_lektor,
            nama_periode='SKP Tahun 2026',
            tahun=2026,
            tanggal_mulai=date(2026, 1, 1),
            tanggal_selesai=date(2026, 12, 31),
            status='DIBUKA',
        )
        pejabat = PejabatPenilaiSKP.objects.create(
            nama_lengkap='Dr. Pejabat Penilai',
            nidn='0400000001',
            jabatan='Wakil Rektor I',
            aktif=True,
        )

        self.client.force_login(self.user_dosen)

        # 1. Halaman Pengabdian menampilkan tree 8 opsi & label 4 kolom baru
        r_abdi_get = self.client.get(reverse('daftar_kegiatan', args=[periode.id, 'pengabdian']))
        self.assertEqual(r_abdi_get.status_code, 200)
        self.assertContains(r_abdi_get, 'Pelaksanaan Pengabdian Kepada Masyarakat')
        self.assertContains(r_abdi_get, 'Berdasarkan bidang keahlian')
        self.assertContains(r_abdi_get, 'Judul Kegiatan/Artikel Pengabdian')
        self.assertContains(r_abdi_get, 'Uraian Kegiatan &amp; Lokasi/Uraian Artikel Pengabdian')
        self.assertContains(r_abdi_get, 'Tahun Kegiatan/Publish Artikel Pengabdian')
        self.assertContains(r_abdi_get, 'Nomor SK Penugasan/Tautan Artikel Pengabdian')
        self.assertEqual(len(KegiatanDosen.get_kategori_pelaksanaan_options('PENGABDIAN')), 8)

        # Tolak kategori pengabdian yang tidak valid
        r_abdi_bad = self.client.post(
            reverse('daftar_kegiatan', args=[periode.id, 'pengabdian']),
            {
                'kategori_pelaksanaan': 'Kategori Ngawur Tidak Ada',
                'judul_kegiatan': 'Pelatihan Uji',
                'uraian_kegiatan': 'Uraian',
            },
        )
        self.assertEqual(r_abdi_bad.status_code, 200)
        self.assertIn('kategori_pelaksanaan', r_abdi_bad.context['form'].errors)

        # Simpan Pengabdian dengan kategori valid & tautan artikel
        kat_abdi = 'Berdasarkan bidang keahlian'
        r_abdi_post = self.client.post(
            reverse('daftar_kegiatan', args=[periode.id, 'pengabdian']),
            {
                'kategori_pelaksanaan': kat_abdi,
                'judul_kegiatan': 'Pelatihan Desain Produk UMKM',
                'uraian_kegiatan': 'Pendampingan kemasan di Sukabumi',
                'tahun_kegiatan': '2026',
                'nomor_sk': 'https://jurnal.nusaputra.ac.id/pengabdian/artikel-1',
            },
        )
        self.assertRedirects(r_abdi_post, reverse('daftar_kegiatan', args=[periode.id, 'pengabdian']))

        # 2. Halaman Penunjang TIDAK lagi menampilkan kotak kategori kegiatan (tetap 3 kolom asli)
        r_tunj_get = self.client.get(reverse('daftar_kegiatan', args=[periode.id, 'penunjang']))
        self.assertEqual(r_tunj_get.status_code, 200)
        self.assertNotContains(r_tunj_get, 'kat-tree-box')
        self.assertNotContains(r_tunj_get, 'Penunjang Kegiatan Akademik Dosen')
        self.assertEqual(KegiatanDosen.get_kategori_pelaksanaan_options('PENUNJANG'), [])

        # Simpan Penunjang dengan 3 kolom normal
        r_tunj_post = self.client.post(
            reverse('daftar_kegiatan', args=[periode.id, 'penunjang']),
            {
                'judul_kegiatan': 'Asosiasi Desainer Indonesia',
                'profesi_peran': 'Sekretaris Jenderal',
                'nomor_sk': 'SK-ORG-02/2026',
            },
        )
        self.assertRedirects(r_tunj_post, reverse('daftar_kegiatan', args=[periode.id, 'penunjang']))

        # 3. Tampil di Rekap SKP dan masuk ke Word SKP
        r_rekap = self.client.get(reverse('rekap_skp', args=[periode.id]))
        self.assertEqual(r_rekap.status_code, 200)
        self.assertContains(r_rekap, kat_abdi)
        self.assertContains(r_rekap, 'Sekretaris Jenderal')

        kegiatan_qs = list(KegiatanDosen.objects.filter(dosen=self.dosen_lektor, periode=periode))
        doc_buf = generate_skp_docx(self.dosen_lektor, periode, kegiatan_qs, pejabat)
        doc = Document(doc_buf)
        all_txt = '\n'.join(c.text for t in doc.tables for row in t.rows for c in row.cells)
        self.assertIn(kat_abdi, all_txt)
        self.assertIn('Sekretaris Jenderal', all_txt)

    def test_bagian_3_dan_5_pengajuan_jad_khusus_admin(self):
        from skp.models import PengajuanJAD

        pengajuan = PengajuanJAD.objects.create(
            dosen=self.dosen_lektor,
            jalur='LEKTOR_KE_ATAS',
            jabatan_asal='Asisten Ahli',
            jabatan_tujuan='Lektor',
            bidang_ilmu='Desain Produk',
            tanggal_ba_komite=date(2026, 11, 24),
            tanggal_surat_pengantar=date(2026, 11, 25),
            nomor_ba_komite='009/BA-K/NPU/XII/2026',
            nomor_surat_pengantar='010/Spn/NPU/XII/2026',
        )

        # 1. Dosen biasa tidak melihat Bagian 3 (Tanggal Dokumen) & Bagian 5 (Nomor Surat)
        #    serta halaman buat baru tetap berjalan tanpa error initial tanggal
        self.client.force_login(self.user_dosen)
        r_new_dosen = self.client.get(reverse('jad_create'))
        self.assertEqual(r_new_dosen.status_code, 200)
        self.assertNotContains(r_new_dosen, 'Tanggal Dokumen')
        self.assertNotContains(r_new_dosen, '5. Nomor Surat')
        self.assertContains(r_new_dosen, '3. Data Diri Dosen')

        r_form_dosen = self.client.get(reverse('jad_edit', args=[pengajuan.id]))
        self.assertEqual(r_form_dosen.status_code, 200)
        self.assertNotContains(r_form_dosen, 'Tanggal Dokumen')
        self.assertNotContains(r_form_dosen, 'name="tanggal_ba_komite"')
        self.assertNotContains(r_form_dosen, '5. Nomor Surat')
        self.assertNotContains(r_form_dosen, 'name="nomor_ba_komite"')

        r_post_dosen = self.client.post(
            reverse('jad_edit', args=[pengajuan.id]),
            {
                'jalur': 'LEKTOR_KE_ATAS',
                'jabatan_asal': 'Asisten Ahli',
                'jabatan_tujuan': 'Lektor',
                'bidang_ilmu': 'Desain Produk Baru',
                'fakultas': 'Teknik Komputer dan Desain',
                'prodi': 'Desain Komunikasi Visual',
                'nama_lengkap': self.dosen_lektor.nama_lengkap,
                'tanggal_ba_komite': '2030-01-01',
                'tanggal_surat_pengantar': '2030-01-01',
                'nomor_ba_komite': '999/RETAS/2026',
                'nomor_surat_pengantar': '999/RETAS/2026',
                'karya-TOTAL_FORMS': '1',
                'karya-INITIAL_FORMS': '0',
                'karya-MIN_NUM_FORMS': '0',
                'karya-MAX_NUM_FORMS': '1000',
            },
        )
        self.assertRedirects(r_post_dosen, reverse('jad_detail', args=[pengajuan.id]))
        pengajuan.refresh_from_db()
        self.assertEqual(pengajuan.bidang_ilmu, 'Desain Produk Baru')
        self.assertEqual(pengajuan.tanggal_ba_komite, date(2026, 11, 24))
        self.assertEqual(pengajuan.tanggal_surat_pengantar, date(2026, 11, 25))
        self.assertEqual(pengajuan.nomor_ba_komite, '009/BA-K/NPU/XII/2026')
        self.assertEqual(pengajuan.nomor_surat_pengantar, '010/Spn/NPU/XII/2026')

        # 2. Akun Tim Penilai AA non-admin juga tidak melihat Bagian 3 & 5 (khusus admin)
        self.client.force_login(self.user_penilai)
        r_form_penilai = self.client.get(reverse('jad_edit', args=[pengajuan.id]))
        self.assertEqual(r_form_penilai.status_code, 200)
        self.assertNotContains(r_form_penilai, 'Tanggal Dokumen')
        self.assertNotContains(r_form_penilai, '5. Nomor Surat')

        # 3. Akun Admin melihat & dapat mengubah Bagian 3 & Bagian 5
        self.client.post(
            '/admin/login/',
            {'username': 'admin_jad', 'password': 'AdminPassword#2026', 'next': '/admin/'},
        )
        r_form_admin = self.client.get(reverse('admin_jad_edit', args=[pengajuan.id]))
        self.assertEqual(r_form_admin.status_code, 200)
        self.assertContains(r_form_admin, '3. Tanggal Dokumen')
        self.assertContains(r_form_admin, 'name="tanggal_ba_komite"')
        self.assertContains(r_form_admin, '4. Data Diri Dosen')
        self.assertContains(r_form_admin, '5. Nomor Surat')
        self.assertContains(r_form_admin, 'name="nomor_ba_komite"')

        r_post_admin = self.client.post(
            reverse('admin_jad_edit', args=[pengajuan.id]),
            {
                'jalur': 'LEKTOR_KE_ATAS',
                'jabatan_asal': 'Asisten Ahli',
                'jabatan_tujuan': 'Lektor',
                'bidang_ilmu': 'Desain Produk Baru',
                'fakultas': 'Teknik Komputer dan Desain',
                'prodi': 'Desain Komunikasi Visual',
                'nama_lengkap': self.dosen_lektor.nama_lengkap,
                'tanggal_ba_komite': '2026-12-10',
                'tanggal_surat_pengantar': '2026-12-11',
                'nomor_ba_komite': '021/BA-K/NPU/XII/2026',
                'nomor_surat_pengantar': '022/Spn/NPU/XII/2026',
                'proporsi_penelitian': '45%',
                'karya-TOTAL_FORMS': '1',
                'karya-INITIAL_FORMS': '0',
                'karya-MIN_NUM_FORMS': '0',
                'karya-MAX_NUM_FORMS': '1000',
            },
        )
        self.assertRedirects(r_post_admin, reverse('admin_jad_detail', args=[pengajuan.id]))
        pengajuan.refresh_from_db()
        self.assertEqual(pengajuan.tanggal_ba_komite, date(2026, 12, 10))
        self.assertEqual(pengajuan.tanggal_surat_pengantar, date(2026, 12, 11))
        self.assertEqual(pengajuan.nomor_ba_komite, '021/BA-K/NPU/XII/2026')
        self.assertEqual(pengajuan.nomor_surat_pengantar, '022/Spn/NPU/XII/2026')
        self.assertEqual(pengajuan.proporsi_penelitian, '45%')

    def test_font_rockwell_12_14_dan_margin_aman_kop_semua_dokumen_jad(self):
        from skp.jad_docx_generator import (
            AA_DOC_CODES,
            LEKTOR_DOC_CODES,
            generate_jad_document_bytes,
        )
        from skp.models import KaryaIlmiahJAD, PengajuanJAD

        pengajuan = PengajuanJAD.objects.create(
            dosen=self.dosen_lektor,
            jalur='ASISTEN_AHLI',
            jabatan_asal='Tenaga Pengajar',
            jabatan_tujuan='Asisten Ahli',
            bidang_ilmu='Desain Produk dan Material',
            fakultas='Teknik Komputer dan Desain',
            prodi='Desain Komunikasi Visual',
            tanggal_ba_komite=date(2026, 11, 24),
            tanggal_pakta_keabsahan=date(2026, 11, 24),
            tanggal_pakta_validasi=date(2026, 11, 24),
            tanggal_ba_senat=date(2026, 11, 24),
            tanggal_surat_pengantar=date(2026, 11, 24),
            tanggal_pernyataan_pimpinan=date(2026, 11, 24),
            nomor_ba_komite='001/BA-K/NPU/XI/2026',
            nomor_surat_pengantar='002/Spn/NPU/XI/2026',
        )
        KaryaIlmiahJAD.objects.create(
            pengajuan=pengajuan,
            jenis_karya='Jurnal Nasional Sinta 4',
            judul='Judul Uji Rockwell',
            identitas_karya='Jurnal NPU, Vol 1',
            tautan='https://example.com/artikel',
        )

        letterhead_codes = {
            'BA_KOMITE', 'PAKTA_VALIDASI', 'SURAT_PENGANTAR', 'PERNYATAAN_PIMPINAN',
            'AA_PAK_PRESTASI', 'AA_KONVERSI_AK', 'AA_AKUMULASI_AK', 'AA_SK_REKTOR',
        }
        titled_codes = set(LEKTOR_DOC_CODES + AA_DOC_CODES) - {'SURAT_PENGANTAR'}

        for code in LEKTOR_DOC_CODES + AA_DOC_CODES:
            _, data = generate_jad_document_bytes(pengajuan, code)
            doc = Document(io.BytesIO(data))
            self.assertEqual(doc.styles['Normal'].font.name, 'Rockwell', f'Normal style bukan Rockwell pada {code}')
            self.assertEqual(round(doc.styles['Normal'].font.size.pt), 12, f'Normal size bukan 12pt pada {code}')

            if code in letterhead_codes:
                sec = doc.sections[0]
                self.assertGreaterEqual(sec.top_margin.cm, 4.4, f'Top margin {code} terlalu kecil ({sec.top_margin.cm:.2f}cm)')
                self.assertGreaterEqual(sec.bottom_margin.cm, 4.6, f'Bottom margin {code} terlalu kecil ({sec.bottom_margin.cm:.2f}cm)')

            sizes_found = set()
            all_paragraphs = list(doc.paragraphs)
            for t in doc.tables:
                for row in t.rows:
                    for cell in row.cells:
                        all_paragraphs.extend(cell.paragraphs)
            for p in all_paragraphs:
                for run in p.runs:
                    if not run.text or not run.text.strip():
                        continue
                    self.assertEqual(run.font.name, 'Rockwell', f'Run non-Rockwell ({run.font.name}) pada {code}: {run.text!r}')
                    pt = round(run.font.size.pt) if run.font.size else 12
                    self.assertIn(pt, (12, 14), f'Ukuran font bukan 12/14pt ({pt}pt) pada {code}: {run.text!r}')
                    sizes_found.add(pt)

            self.assertIn(12, sizes_found, f'Tidak ada teks 12pt pada {code}')
            if code in titled_codes:
                self.assertIn(14, sizes_found, f'Tidak ada judul 14pt pada {code}')

    def test_dropdown_identitas_popup_bantuan_login_dan_visualisasi_2_slide(self):
        # 1. Halaman login menyediakan link & modal pop-up bantuan lupa password dengan 3 kontak
        r_login = self.client.get(reverse('login'))
        self.assertEqual(r_login.status_code, 200)
        self.assertContains(r_login, 'Butuh Bantuan Atau Lupa Password?')
        self.assertContains(r_login, 'id="modalBantuanLogin"')
        self.assertContains(r_login, 'lsu@nusaputra.ac.id')
        self.assertContains(r_login, '085720951798')
        self.assertContains(r_login, 'https://wa.me/6285720951798')
        self.assertContains(r_login, 'Ruangan LSU Lt. 6 Gedung B Universitas Nusa Putra')
        self.assertContains(r_login, 'Created By maulidyuswan.vercel.app')
        self.assertContains(r_login, 'https://maulidyuswan.vercel.app')

        # 2. Dashboard Dosen memiliki dropdown identitas ringkas di navbar, tanpa tombol dobel Opsi Akun
        self.client.force_login(self.user_dosen)
        r_dash = self.client.get(reverse('dashboard'))
        self.assertEqual(r_dash.status_code, 200)
        self.assertContains(r_dash, 'dropdown-menu')
        self.assertContains(r_dash, 'Profil Dosen')
        self.assertContains(r_dash, 'Arsip Dokumen')
        self.assertContains(r_dash, 'Informasi Persyaratan JAD')
        self.assertContains(r_dash, 'id="modalInfoJAD"')
        self.assertNotContains(r_dash, 'Opsi Akun')

        # 3. Dashboard Admin memiliki dropdown identitas ringkas
        self.client.post(
            '/admin/login/',
            {'username': 'admin_jad', 'password': 'AdminPassword#2026', 'next': '/admin/'},
        )
        r_admin = self.client.get('/admin/')
        self.assertEqual(r_admin.status_code, 200)
        self.assertContains(r_admin, 'Administrator Sistem')
        self.assertContains(r_admin, 'Informasi Persyaratan JAD')
        self.assertContains(r_admin, 'Ganti Password')

        # 4. Visualisasi JAD memiliki 2 slide (Pie Chart + Line Chart Tren Kenaikan JAD per Tahun) yang otomatis menghitung TMT
        r_vis = self.client.get(reverse('admin_jad_visualisasi'))
        self.assertEqual(r_vis.status_code, 200)
        self.assertContains(r_vis, 'id="slidePie"')
        self.assertContains(r_vis, 'id="slideLine"')
        self.assertContains(r_vis, 'id="jadPieChart"')
        self.assertContains(r_vis, 'id="jadTrendLineChart"')
        self.assertContains(r_vis, 'id="btnNextSlide"')
        self.assertContains(r_vis, 'Perbandingan Persentase Kenaikan JAD Universitas Nusa Putra')
        trend_data = r_vis.context['trend_data']
        self.assertTrue(len(trend_data) >= 1)
        # self.dosen_lektor (Asisten Ahli, TMT 2023) & self.dosen_penilai (Lektor, TMT 2022) terhitung otomatis
        kumulatif_terakhir = trend_data[-1]['kumulatif']
        self.assertGreaterEqual(kumulatif_terakhir, 2)
        self.assertGreater(trend_data[-1]['percent_kumulatif'], 0)

    def test_tambah_edit_dan_hapus_foto_profil_dosen(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        def _make_img(color, fmt='PNG', ext='png', size=(800, 800)):
            buf = io.BytesIO()
            Image.new('RGB', size, color=color).save(buf, format=fmt)
            return SimpleUploadedFile(f'avatar.{ext}', buf.getvalue(), content_type=f'image/{ext}')

        self.client.force_login(self.user_dosen)

        # 1. Awalnya belum ada foto -> tombol "Tambah Foto" tampil, endpoint foto 404
        r_get = self.client.get(reverse('profil_dosen'))
        self.assertEqual(r_get.status_code, 200)
        self.assertContains(r_get, 'Tambah Foto')
        self.assertNotContains(r_get, 'Hapus Foto')
        self.assertEqual(self.client.get(reverse('foto_profil_dosen', args=[self.dosen_lektor.id])).status_code, 404)

        # 2. Tolak file bukan gambar
        bad_file = SimpleUploadedFile('bukan_gambar.txt', b'hello', content_type='text/plain')
        r_bad = self.client.post(
            reverse('profil_dosen'),
            {'nama_lengkap': self.dosen_lektor.nama_lengkap, 'foto_profil': bad_file},
        )
        self.assertEqual(r_bad.status_code, 200)
        self.assertIn('foto_profil', r_bad.context['form'].errors)

        # 3. Tambah foto profil valid (PNG 800x800 -> otomatis diperkecil <= 600px & disimpan ringan di DB Neon Tech)
        r_add = self.client.post(
            reverse('profil_dosen'),
            {'nama_lengkap': self.dosen_lektor.nama_lengkap, 'foto_profil': _make_img((126, 26, 76), 'PNG', 'png')},
        )
        self.assertRedirects(r_add, reverse('profil_dosen'))
        self.dosen_lektor.refresh_from_db()
        self.assertTrue(self.dosen_lektor.has_foto_profil)
        self.assertTrue(bool(self.dosen_lektor.foto_profil_data))
        self.assertFalse(bool(self.dosen_lektor.foto_profil))
        first_name = self.dosen_lektor.foto_profil_nama

        # Endpoint foto mengembalikan 200 image/png & tampil di profil + dashboard
        r_img = self.client.get(reverse('foto_profil_dosen', args=[self.dosen_lektor.id]))
        self.assertEqual(r_img.status_code, 200)
        self.assertEqual(r_img['Content-Type'], 'image/png')
        img_bytes = r_img.content
        with Image.open(io.BytesIO(img_bytes)) as saved_img:
            self.assertLessEqual(max(saved_img.size), 600)

        r_after_add = self.client.get(reverse('profil_dosen'))
        self.assertContains(r_after_add, 'Edit / Ganti Foto')
        self.assertContains(r_after_add, 'Hapus Foto')
        r_dash = self.client.get(reverse('dashboard'))
        self.assertContains(r_dash, reverse('foto_profil_dosen', args=[self.dosen_lektor.id]))

        # 4. Edit / ganti foto profil dengan JPEG baru
        r_edit = self.client.post(
            reverse('profil_dosen'),
            {'nama_lengkap': self.dosen_lektor.nama_lengkap, 'foto_profil': _make_img((37, 99, 235), 'JPEG', 'jpg')},
        )
        self.assertRedirects(r_edit, reverse('profil_dosen'))
        self.dosen_lektor.refresh_from_db()
        self.assertNotEqual(self.dosen_lektor.foto_profil_nama, first_name)
        r_img2 = self.client.get(reverse('foto_profil_dosen', args=[self.dosen_lektor.id]))
        self.assertEqual(r_img2.status_code, 200)
        self.assertEqual(r_img2['Content-Type'], 'image/jpeg')

        # Dosen lain (non-penilai) tidak bisa mengakses foto profil dosen ini
        self.client.force_login(self.user_tp)
        self.assertEqual(self.client.get(reverse('foto_profil_dosen', args=[self.dosen_lektor.id])).status_code, 404)

        # 5. Hapus foto profil
        self.client.force_login(self.user_dosen)
        r_del = self.client.post(reverse('profil_dosen'), {'hapus_foto': '1'})
        self.assertRedirects(r_del, reverse('profil_dosen'))
        self.dosen_lektor.refresh_from_db()
        self.assertFalse(self.dosen_lektor.has_foto_profil)
        self.assertFalse(bool(self.dosen_lektor.foto_profil_data))
        self.assertEqual(self.client.get(reverse('foto_profil_dosen', args=[self.dosen_lektor.id])).status_code, 404)
        r_after_del = self.client.get(reverse('profil_dosen'))
        self.assertContains(r_after_del, 'Tambah Foto')
        self.assertNotContains(r_after_del, 'Hapus Foto')

    def test_alur_2_penguncian_berkas_jad_dan_notifikasi_dua_arah(self):
        from skp.models import DokumenJAD, Notifikasi, PengajuanJAD

        # 1. Dosen buat pengajuan Lektor -> terkunci sebelum Admin isi Tanggal & No. Surat + kirim notif ke Admin
        self.client.force_login(self.user_dosen)
        r_create = self.client.post(
            reverse('jad_create'),
            {
                'jalur': 'LEKTOR_KE_ATAS',
                'jabatan_asal': 'Asisten Ahli',
                'jabatan_tujuan': 'Lektor',
                'bidang_ilmu': 'Desain Interaksi',
                'fakultas': 'Teknik Komputer dan Desain',
                'prodi': 'Desain Komunikasi Visual',
                'nama_lengkap': self.dosen_lektor.nama_lengkap,
                'karya-TOTAL_FORMS': '1',
                'karya-INITIAL_FORMS': '0',
                'karya-MIN_NUM_FORMS': '0',
                'karya-MAX_NUM_FORMS': '1000',
                'karya-0-jenis_karya': 'Jurnal Nasional Sinta 3',
                'karya-0-judul': 'Artikel Uji Alur 2',
                'karya-0-identitas_karya': 'Jurnal NPU Vol 5',
                'karya-0-tautan': 'https://example.com/jurnal',
            },
        )
        pengajuan = PengajuanJAD.objects.order_by('-id').first()
        self.assertIsNotNone(pengajuan)
        self.assertRedirects(r_create, reverse('jad_detail', args=[pengajuan.id]))
        self.assertFalse(pengajuan.berkas_admin_lengkap)

        # Dosen melihat status terkunci dan dilarang mengunduh sebelum Admin mengisi Tanggal & Nomor Surat
        r_det_locked = self.client.get(reverse('jad_detail', args=[pengajuan.id]))
        self.assertContains(r_det_locked, 'Menunggu Tanggal &amp; No. Surat Admin')
        self.assertContains(r_det_locked, 'Terkunci')
        self.assertRedirects(
            self.client.post(reverse('jad_generate_doc', args=[pengajuan.id, 'BA_KOMITE'])),
            reverse('jad_detail', args=[pengajuan.id]),
        )
        self.assertRedirects(
            self.client.post(reverse('jad_generate_bundle', args=[pengajuan.id, 'lektor'])),
            reverse('jad_detail', args=[pengajuan.id]),
        )

        # Admin otomatis mendapat notifikasi JAD_BARU
        notif_admin = Notifikasi.objects.filter(penerima=self.admin_user, kategori='JAD_BARU').first()
        self.assertIsNotNone(notif_admin)
        self.assertFalse(notif_admin.sudah_dibaca)
        self.assertEqual(notif_admin.tautan, f'/admin/jad/{pengajuan.id}/')

        # 2. Admin login, klik notifikasi -> otomatis tertandai dibaca & redirect ke detail admin
        self.client.post(
            '/admin/login/',
            {'username': 'admin_jad', 'password': 'AdminPassword#2026', 'next': '/admin/'},
        )
        r_admin_dash = self.client.get('/admin/')
        self.assertEqual(r_admin_dash.context['notif_unread_count'], 1)
        r_read_adm = self.client.get(reverse('admin_baca_notifikasi', args=[notif_admin.id]))
        self.assertRedirects(r_read_adm, f'/admin/jad/{pengajuan.id}/')
        notif_admin.refresh_from_db()
        self.assertTrue(notif_admin.sudah_dibaca)

        # 3. Admin mengisi Tanggal Dokumen & Nomor Surat -> otomatis arsipkan 6 Word & kirim notif JAD_SIAP ke Dosen
        r_admin_fill = self.client.post(
            reverse('admin_jad_edit', args=[pengajuan.id]),
            {
                'jalur': 'LEKTOR_KE_ATAS',
                'jabatan_asal': 'Asisten Ahli',
                'jabatan_tujuan': 'Lektor',
                'bidang_ilmu': 'Desain Interaksi',
                'fakultas': 'Teknik Komputer dan Desain',
                'prodi': 'Desain Komunikasi Visual',
                'nama_lengkap': self.dosen_lektor.nama_lengkap,
                'tanggal_ba_komite': '2026-12-10',
                'tanggal_pakta_keabsahan': '2026-12-10',
                'tanggal_pakta_validasi': '2026-12-10',
                'tanggal_ba_senat': '2026-12-10',
                'tanggal_surat_pengantar': '2026-12-10',
                'tanggal_pernyataan_pimpinan': '2026-12-10',
                'nomor_ba_komite': '088/BA-K/NPU/XII/2026',
                'nomor_ba_senat': '089/BA-S/NPU/XII/2026',
                'nomor_surat_pengantar': '090/Spn/NPU/XII/2026',
                'proporsi_penelitian': '40%',
                'karya-TOTAL_FORMS': '1',
                'karya-INITIAL_FORMS': '1',
                'karya-MIN_NUM_FORMS': '0',
                'karya-MAX_NUM_FORMS': '1000',
                'karya-0-id': str(pengajuan.karya_ilmiah.first().id),
                'karya-0-jenis_karya': 'Jurnal Nasional Sinta 3',
                'karya-0-judul': 'Artikel Uji Alur 2',
                'karya-0-identitas_karya': 'Jurnal NPU Vol 5',
                'karya-0-tautan': 'https://example.com/jurnal',
            },
        )
        self.assertRedirects(r_admin_fill, reverse('admin_jad_detail', args=[pengajuan.id]))
        pengajuan.refresh_from_db()
        self.assertTrue(pengajuan.berkas_admin_lengkap)
        self.assertEqual(DokumenJAD.objects.filter(pengajuan=pengajuan).count(), 6)

        # Dosen menerima notifikasi JAD_SIAP & sekarang bisa mengunduh 6 berkas Word bernomor surat Admin
        notif_dosen = Notifikasi.objects.filter(penerima=self.user_dosen, kategori='JAD_SIAP').first()
        self.assertIsNotNone(notif_dosen)
        self.assertFalse(notif_dosen.sudah_dibaca)

        self.client.force_login(self.user_dosen)
        r_det_open = self.client.get(reverse('jad_detail', args=[pengajuan.id]))
        self.assertContains(r_det_open, 'Tanggal &amp; No. Surat Lengkap')
        self.assertEqual(r_det_open.context['notif_unread_count'], 1)

        r_dl = self.client.post(reverse('jad_generate_doc', args=[pengajuan.id, 'SURAT_PENGANTAR']))
        self.assertEqual(r_dl.status_code, 200)
        doc = Document(io.BytesIO(r_dl.content))
        txt = '\n'.join(p.text for p in doc.paragraphs)
        for t in doc.tables:
            for row in t.rows:
                for c in row.cells:
                    txt += '\n' + c.text
        self.assertIn('090/Spn/NPU/XII/2026', txt)

        # Tandai semua dibaca oleh Dosen -> unread menjadi 0
        self.client.post(reverse('baca_semua_notifikasi'), {'next': '/dashboard/'})
        self.assertEqual(Notifikasi.objects.filter(penerima=self.user_dosen, sudah_dibaca=False).count(), 0)

        # 4. Admin membuka Periode SKP baru -> Dosen menerima notifikasi SKP_PERIODE
        self.client.post(
            reverse('admin:skp_periodeskp_add'),
            {
                'dosen': self.dosen_lektor.id,
                'nama_periode': 'SKP Notif 2026',
                'tahun': '2026',
                'tanggal_mulai': '2026-01-01',
                'tanggal_selesai': '2026-12-31',
                'status': 'DIBUKA',
            },
        )
        self.assertTrue(
            Notifikasi.objects.filter(penerima=self.user_dosen, kategori='SKP_PERIODE').exists()
        )

    def test_revisi_syarat_jad_berita_dan_arsip_dokumen(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from skp.models import ArsipDokumenDosen, Berita, Notifikasi

        # 1. Informasi Persyaratan JAD memuat SINTA 2, SINTA 1, Penulis Pertama, & Bukti Korespondensi
        self.client.force_login(self.user_dosen)
        r_dash = self.client.get(reverse('dashboard'))
        self.assertEqual(r_dash.status_code, 200)
        self.assertContains(r_dash, 'SINTA 4')
        self.assertContains(r_dash, 'SINTA 2')
        self.assertContains(r_dash, 'SINTA 1')
        self.assertContains(r_dash, 'Scopus Q2')
        self.assertContains(r_dash, 'Penulis Pertama')
        self.assertContains(r_dash, 'Bukti Korespondensi')

        # 2. Admin input Berita -> tampil di Dashboard SEMUA dosen (tanpa spam notifikasi lonceng)
        self.client.post(
            '/admin/login/',
            {'username': 'admin_jad', 'password': 'AdminPassword#2026', 'next': '/admin/'},
        )
        r_adm_idx = self.client.get('/admin/')
        self.assertEqual(r_adm_idx.status_code, 200)
        self.assertContains(r_adm_idx, 'Arsip Dokumen')
        self.assertContains(r_adm_idx, 'Berita')

        r_add_berita = self.client.post(
            reverse('admin:skp_berita_add'),
            {
                'judul': 'Jadwal Pengusulan JAD Semester Genap 2026',
                'isi': 'Mohon seluruh dosen melengkapi berkas JAD sebelum tanggal 30.',
                'tautan': 'https://nusaputra.ac.id/pengumuman-jad',
                'disematkan': 'on',
                'aktif': 'on',
            },
        )
        self.assertRedirects(r_add_berita, reverse('admin:skp_berita_changelist'))
        Berita.objects.create(judul='Berita Tersembunyi', isi='Draft', aktif=False)

        # Tidak mengirim notifikasi lonceng
        self.assertEqual(Notifikasi.objects.count(), 0)

        # Tampil di Dashboard kedua user dosen (user_dosen & user_tp)
        for u in (self.user_dosen, self.user_tp):
            self.client.force_login(u)
            r_u = self.client.get(reverse('dashboard'))
            self.assertEqual(r_u.status_code, 200)
            self.assertContains(r_u, 'Jadwal Pengusulan JAD Semester Genap 2026')
            self.assertNotContains(r_u, 'Berita Tersembunyi')

        # 3. Arsip Dokumen (Link Google Drive: Simpan, Buka, Hapus) untuk SK Jafung, Ijazah, Serdos, & Lainnya
        self.client.force_login(self.user_dosen)
        for kat, judul in (
            ('SK_JAFUNG', 'SK Asisten Ahli 2023'),
            ('IJAZAH', 'Ijazah S2 Desain'),
            ('SERDOS', 'Sertifikat Pendidik 2025'),
            ('LAINNYA', 'Sertifikat Kompetensi BNSP'),
        ):
            r_up = self.client.post(
                reverse('riwayat_dokumen'),
                {
                    'kategori': kat,
                    'judul': judul,
                    'nomor_dokumen': f'NO-{kat}-01',
                    'tahun': '2025',
                    'link_drive': f'https://drive.google.com/file/d/{kat.lower()}_doc/view',
                },
            )
            self.assertRedirects(r_up, reverse('riwayat_dokumen'))

        self.assertEqual(ArsipDokumenDosen.objects.filter(dosen=self.dosen_lektor).count(), 4)
        r_arsip_page = self.client.get(reverse('riwayat_dokumen'))
        self.assertEqual(r_arsip_page.status_code, 200)
        self.assertContains(r_arsip_page, 'SK Jabatan Fungsional')
        self.assertContains(r_arsip_page, 'Ijazah Dosen')
        self.assertContains(r_arsip_page, 'Sertifikasi Dosen (Serdos)')
        self.assertContains(r_arsip_page, 'Lainnya')
        self.assertContains(r_arsip_page, 'Sertifikat Kompetensi BNSP')
        self.assertContains(r_arsip_page, 'SK Asisten Ahli 2023')
        self.assertContains(r_arsip_page, 'Buka Drive')

        dok_sk = ArsipDokumenDosen.objects.get(dosen=self.dosen_lektor, kategori='SK_JAFUNG')
        r_dl_owner = self.client.get(reverse('unduh_arsip_dokumen', args=[dok_sk.id]))
        self.assertEqual(r_dl_owner.status_code, 302)
        self.assertEqual(r_dl_owner['Location'], 'https://drive.google.com/file/d/sk_jafung_doc/view')

        # Dosen lain tidak bisa mengakses dokumen milik dosen ini
        self.client.force_login(self.user_tp)
        self.assertEqual(self.client.get(reverse('unduh_arsip_dokumen', args=[dok_sk.id])).status_code, 404)

        # Admin bisa lihat daftar Arsip Dokumen & membuka link Drive milik dosen
        r_adm_list = self.client.get(reverse('admin:skp_arsipdokumendosen_changelist'))
        self.assertEqual(r_adm_list.status_code, 200)
        self.assertContains(r_adm_list, 'SK Asisten Ahli 2023')
        self.assertContains(r_adm_list, 'Buka Drive')
        r_dl_adm = self.client.get(reverse('admin_unduh_arsip_dokumen', args=[dok_sk.id]))
        self.assertEqual(r_dl_adm.status_code, 302)
        self.assertEqual(r_dl_adm['Location'], 'https://drive.google.com/file/d/sk_jafung_doc/view')

        # Dosen pemilik bisa menghapus dokumen yang disimpan
        self.client.force_login(self.user_dosen)
        r_del = self.client.post(reverse('hapus_arsip_dokumen', args=[dok_sk.id]))
        self.assertRedirects(r_del, reverse('riwayat_dokumen'))
        self.assertFalse(ArsipDokumenDosen.objects.filter(pk=dok_sk.id).exists())

    def test_sistem_bebas_cloudinary_menggunakan_neon_dan_link_drive(self):
        from django.conf import settings as dj_settings

        self.assertNotIn('cloudinary', dj_settings.INSTALLED_APPS)
        self.assertNotIn('cloudinary_storage', dj_settings.INSTALLED_APPS)
        self.assertEqual(
            dj_settings.STORAGES['default']['BACKEND'],
            'django.core.files.storage.FileSystemStorage',
        )

    def test_aturan_dosen_tetap_tidak_tetap_nonaktif_dan_otomasi_admin(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from skp.models import ArsipDokumenDosen, DEFAULT_DOSEN_PASSWORD

        self.client.post(
            '/admin/login/',
            {'username': 'admin_jad', 'password': 'AdminPassword#2026', 'next': '/admin/'},
        )

        # 1. Admin tambah Dosen Tetap baru tanpa mengisi User -> akun otomatis dibuat (sandi Nusaputraku, wajib ganti password)
        r_add_tetap = self.client.post(
            reverse('admin:skp_dosen_add'),
            {
                'nama_lengkap': 'Dosen Tetap Baru, M.Kom',
                'nidn': '0499001122',
                'homebase_prodi': 'Teknik Informatika (S1)',
                'status_dosen_tetap': 'Dosen Tetap',
                'jabatan_fungsional': 'Asisten Ahli',
                'tmt_jabatan_fungsional': '2023-01-01',
                'aktif': 'on',
            },
        )
        self.assertRedirects(r_add_tetap, reverse('admin:skp_dosen_changelist'))
        d_tetap = Dosen.objects.select_related('user').get(nidn='0499001122')
        self.assertIsNotNone(d_tetap.user)
        self.assertEqual(d_tetap.user.username, '0499001122')
        self.assertTrue(d_tetap.user.check_password(DEFAULT_DOSEN_PASSWORD))
        self.assertTrue(d_tetap.wajib_ganti_password)

        # 2. Admin tambah Dosen Tidak Tetap -> TIDAK dibuatkan akun login, TIDAK masuk Visualisasi JAD, tapi bisa diarsipkan
        r_add_tt = self.client.post(
            reverse('admin:skp_dosen_add'),
            {
                'nama_lengkap': 'Dosen Tidak Tetap Uji, M.T',
                'nidn': '8999003344',
                'homebase_prodi': 'Teknik Sipil (S1)',
                'status_dosen_tetap': 'Dosen Tidak Tetap',
                'jabatan_fungsional': 'Lektor',
                'tmt_jabatan_fungsional': '2022-01-01',
                'aktif': 'on',
            },
        )
        self.assertRedirects(r_add_tt, reverse('admin:skp_dosen_changelist'))
        d_tt = Dosen.objects.get(nidn='8999003344')
        self.assertIsNone(d_tt.user)
        self.assertFalse(d_tt.is_dosen_tetap)

        # Visualisasi hanya menampilkan Dosen Tetap Aktif (d_tetap ada, d_tt tidak masuk)
        r_vis = self.client.get(reverse('admin_jad_visualisasi'))
        self.assertEqual(r_vis.status_code, 200)
        self.assertContains(r_vis, 'Dosen Tetap Baru, M.Kom')
        self.assertNotContains(r_vis, 'Dosen Tidak Tetap Uji, M.T')

        # Arsip Dokumen Admin dapat menyimpan & mengunduh file milik Dosen Tidak Tetap
        pdf_tt = SimpleUploadedFile('ijazah_tt.pdf', b'%PDF-1.4 ijazah tidak tetap', content_type='application/pdf')
        arsip_tt = ArsipDokumenDosen.objects.create(
            dosen=d_tt,
            kategori='IJAZAH',
            judul='Ijazah S2 Tidak Tetap',
            file_dokumen=pdf_tt,
        )
        r_dl_tt = self.client.get(reverse('admin_unduh_arsip_dokumen', args=[arsip_tt.id]))
        self.assertEqual(r_dl_tt.status_code, 200)
        r_dl_tt.close()

        # 3. Nonaktifkan Dosen Tetap (berhenti) -> akun nonaktif, keluar dari Visualisasi, namun Arsip tetap utuh & bisa diunduh Admin
        pdf_t = SimpleUploadedFile('sk_tetap.pdf', b'%PDF-1.4 sk tetap', content_type='application/pdf')
        arsip_t = ArsipDokumenDosen.objects.create(
            dosen=d_tetap,
            kategori='SK_JAFUNG',
            judul='SK Asisten Ahli Tetap',
            file_dokumen=pdf_t,
        )
        r_deact = self.client.post(
            reverse('admin:skp_dosen_changelist'),
            {
                'action': 'nonaktifkan_dosen',
                '_selected_action': [str(d_tetap.id)],
            },
        )
        self.assertRedirects(r_deact, reverse('admin:skp_dosen_changelist'))
        d_tetap.refresh_from_db()
        d_tetap.user.refresh_from_db()
        self.assertFalse(d_tetap.aktif)
        self.assertFalse(d_tetap.user.is_active)

        # Tidak masuk Visualisasi lagi
        r_vis_after = self.client.get(reverse('admin_jad_visualisasi'))
        self.assertNotContains(r_vis_after, 'Dosen Tetap Baru, M.Kom')

        # Tidak bisa login lagi
        r_try_login = self.client.post(
            reverse('login'),
            {'identifier': '0499001122', 'password': DEFAULT_DOSEN_PASSWORD},
        )
        self.assertEqual(r_try_login.status_code, 200)

        # Arsip dokumen tetap tersimpan & bisa diunduh Admin
        self.assertTrue(ArsipDokumenDosen.objects.filter(pk=arsip_t.id).exists())
        r_dl_t = self.client.get(reverse('admin_unduh_arsip_dokumen', args=[arsip_t.id]))
        self.assertEqual(r_dl_t.status_code, 200)
        r_dl_t.close()

        # 4. Aktifkan kembali & Reset password ke Nusaputraku
        self.client.post(
            reverse('admin:skp_dosen_changelist'),
            {'action': 'aktifkan_kembali_dosen', '_selected_action': [str(d_tetap.id)]},
        )
        d_tetap.refresh_from_db()
        d_tetap.user.refresh_from_db()
        self.assertTrue(d_tetap.aktif)
        self.assertTrue(d_tetap.user.is_active)

        d_tetap.user.set_password('PasswordBaru99!')
        d_tetap.user.save()
        d_tetap.wajib_ganti_password = False
        d_tetap.save(update_fields=['wajib_ganti_password'])

        self.client.post(
            reverse('admin:skp_dosen_changelist'),
            {'action': 'reset_password_default', '_selected_action': [str(d_tetap.id)]},
        )
        d_tetap.refresh_from_db()
        d_tetap.user.refresh_from_db()
        self.assertTrue(d_tetap.user.check_password(DEFAULT_DOSEN_PASSWORD))
        self.assertTrue(d_tetap.wajib_ganti_password)

    def test_login_as_impersonate_dan_leave_impersonate_serta_reset_pw(self):
        from skp.models import DEFAULT_DOSEN_PASSWORD

        # 1. Non-admin tidak boleh mengakses Login As
        self.client.force_login(self.user_dosen)
        r_forbid = self.client.post(reverse('admin_login_as_dosen', args=[self.dosen_tp.id]))
        self.assertRedirects(r_forbid, reverse('login'), fetch_redirect_response=False)

        # 2. Admin login & melihat tombol Login As di daftar Data Dosen (termasuk saat ada Dosen Tidak Tetap & halaman add/change)
        d_tt_ui = Dosen.objects.create(
            nama_lengkap='Dosen Tidak Tetap Changelist',
            nidn='8800112233',
            status_dosen_tetap='Dosen Tidak Tetap',
            aktif=True,
        )
        self.client.logout()
        self.client.post(
            '/admin/login/',
            {'username': 'admin_jad', 'password': 'AdminPassword#2026', 'next': '/admin/'},
        )
        r_list = self.client.get(reverse('admin:skp_dosen_changelist'))
        self.assertEqual(r_list.status_code, 200)
        self.assertContains(r_list, reverse('admin_login_as_dosen', args=[self.dosen_lektor.id]))
        self.assertEqual(self.client.get(reverse('admin:skp_dosen_add')).status_code, 200)
        self.assertEqual(self.client.get(reverse('admin:skp_dosen_change', args=[self.dosen_lektor.id])).status_code, 200)
        self.assertEqual(self.client.get(reverse('admin:skp_dosen_change', args=[d_tt_ui.id])).status_code, 200)

        # 3. Admin klik Login As sebagai dosen_lektor -> masuk dashboard dengan banner peran & semua logout jadi Leave Impersonate
        r_imp = self.client.post(reverse('admin_login_as_dosen', args=[self.dosen_lektor.id]))
        self.assertRedirects(r_imp, reverse('dashboard'))

        r_dash = self.client.get(reverse('dashboard'))
        self.assertEqual(r_dash.status_code, 200)
        self.assertContains(r_dash, 'impersonate-banner')
        self.assertContains(r_dash, 'Berperan sebagai')
        self.assertContains(r_dash, 'Dosen Tetap (Asisten Ahli)')
        self.assertContains(r_dash, self.dosen_lektor.nama_lengkap)
        self.assertContains(r_dash, 'Leave Impersonate')
        self.assertNotContains(r_dash, f'action="{reverse("logout")}"')

        # 4. Klik Leave Impersonate -> sesi dosen keluar & langsung kembali ke Dashboard Admin (sesi admin tetap aktif)
        r_leave = self.client.post(reverse('leave_impersonate'))
        self.assertRedirects(r_leave, reverse('admin:index'))
        r_adm_dash = self.client.get(reverse('admin:index'))
        self.assertEqual(r_adm_dash.status_code, 200)

        # Sesi portal dosen sudah keluar (akses dashboard tanpa login redirect ke login)
        r_dash_after = self.client.get(reverse('dashboard'))
        self.assertEqual(r_dash_after.status_code, 302)
        self.assertTrue(r_dash_after.url.startswith(reverse('login')))

        # 5. Uji command reset_password_dosen: semua akun direset kecuali admin & Yuswan
        u_admin = User.objects.create_superuser(username='admin', email='admin@npu.ac.id', password='SecretAdmin#1')
        u_yuswan = User.objects.create_superuser(username='Yuswan', email='yuswan@npu.ac.id', password='SecretYuswan#2')
        self.user_dosen.set_password('CustomDosen#3')
        self.user_dosen.save()
        self.dosen_lektor.wajib_ganti_password = False
        self.dosen_lektor.save(update_fields=['wajib_ganti_password'])

        call_command('reset_password_dosen')

        u_admin.refresh_from_db()
        u_yuswan.refresh_from_db()
        self.user_dosen.refresh_from_db()
        self.dosen_lektor.refresh_from_db()

        self.assertTrue(u_admin.check_password('SecretAdmin#1'))
        self.assertTrue(u_yuswan.check_password('SecretYuswan#2'))
        self.assertTrue(self.user_dosen.check_password(DEFAULT_DOSEN_PASSWORD))
        self.assertTrue(self.dosen_lektor.wajib_ganti_password)

    def test_pembuatan_dokumen_terpisah_dan_7_link_drive_wajib_pengajuan_aa(self):
        from skp.models import DokumenJAD, PengajuanJAD

        # 1. Halaman Pembuatan Dokumen menyatukan 2 kelompok terpisah (6 Berkas Draft JAD & SKP) untuk semua dosen
        self.client.force_login(self.user_tp)
        r_doc_jad = self.client.get(reverse('pembuatan_dokumen'))
        self.assertEqual(r_doc_jad.status_code, 200)
        self.assertContains(r_doc_jad, 'Pembuatan Dokumen')
        self.assertContains(r_doc_jad, 'Kelompok 1: Pembuatan 6 Berkas Draft JAD')
        self.assertContains(r_doc_jad, 'Kelompok 2: Pembuatan SKP')

        r_doc_skp = self.client.get(reverse('pembuatan_dokumen') + '?tab=skp')
        self.assertEqual(r_doc_skp.status_code, 200)
        self.assertContains(r_doc_skp, 'Pembuatan SKP (Sasaran Kinerja Pegawai)')

        # 2. Pengajuan AA: tidak boleh diajukan sebelum semua 7 Link Google Drive (6 Draft + SKP) lengkap
        peng_aa = PengajuanJAD.objects.create(
            dosen=self.dosen_tp,
            jalur='ASISTEN_AHLI',
            jabatan_asal='Tenaga Pengajar',
            jabatan_tujuan='Asisten Ahli',
            bidang_ilmu='Desain Komunikasi Visual',
            status='DRAFT',
        )

        # Simpan bertahap baru 2 dari 7 link
        r_part = self.client.post(
            reverse('jad_upload_dokumen_aa', args=[peng_aa.id]),
            {
                'link_drive_ba_komite': 'https://drive.google.com/file/d/aa1/view',
                'link_drive_skp': 'https://drive.google.com/file/d/aa7/view',
            },
        )
        self.assertRedirects(r_part, reverse('jad_detail', args=[peng_aa.id]))
        peng_aa.refresh_from_db()
        self.assertEqual(peng_aa.aa_dokumen_drive_terisi_count, 2)
        self.assertFalse(peng_aa.aa_dokumen_drive_lengkap)

        # Coba klik Ajukan Sekarang saat baru 2/7 -> ditolak, status tetap DRAFT
        r_sub_fail = self.client.post(reverse('jad_submit_aa', args=[peng_aa.id]), follow=True)
        peng_aa.refresh_from_db()
        self.assertEqual(peng_aa.status, 'DRAFT')
        self.assertContains(r_sub_fail, 'Lengkapi seluruh 7 Link Google Drive')

        # Lengkapi seluruh 7 link Google Drive (6 Draft + SKP)
        r_full = self.client.post(
            reverse('jad_upload_dokumen_aa', args=[peng_aa.id]),
            {
                'link_drive_ba_komite': 'https://drive.google.com/file/d/aa1/view',
                'link_drive_pakta_keabsahan': 'https://drive.google.com/file/d/aa2/view',
                'link_drive_pakta_validasi': 'https://drive.google.com/file/d/aa3/view',
                'link_drive_ba_senat': 'https://drive.google.com/file/d/aa4/view',
                'link_drive_surat_pengantar': 'https://drive.google.com/file/d/aa5/view',
                'link_drive_pernyataan_pimpinan': 'https://drive.google.com/file/d/aa6/view',
                'link_drive_skp': 'https://drive.google.com/file/d/aa7/view',
            },
        )
        self.assertRedirects(r_full, reverse('jad_detail', args=[peng_aa.id]))
        peng_aa.refresh_from_db()
        self.assertTrue(peng_aa.aa_dokumen_drive_lengkap)

        # Sekarang Ajukan Sekarang -> BERHASIL, status menjadi DIAJUKAN
        r_sub_ok = self.client.post(reverse('jad_submit_aa', args=[peng_aa.id]))
        self.assertRedirects(r_sub_ok, reverse('jad_detail', args=[peng_aa.id]))
        peng_aa.refresh_from_db()
        self.assertEqual(peng_aa.status, 'DIAJUKAN')

        # 3. Tim Penilai AA melihat seluruh 7 Link Google Drive pada halaman Penilaian AA
        self.client.force_login(self.user_penilai)
        r_nilai = self.client.get(reverse('jad_nilai_aa', args=[peng_aa.id]))
        self.assertEqual(r_nilai.status_code, 200)
        self.assertContains(r_nilai, 'https://drive.google.com/file/d/aa1/view')
        self.assertContains(r_nilai, 'https://drive.google.com/file/d/aa7/view')
        self.assertContains(r_nilai, '7 / 7 Terisi')

        # 4. Jalur Lektor ke Atas TIDAK menampilkan form upload 7 dokumen pengajuan AA
        peng_lektor = PengajuanJAD.objects.create(
            dosen=self.dosen_lektor,
            jalur='LEKTOR_KE_ATAS',
            jabatan_asal='Asisten Ahli',
            jabatan_tujuan='Lektor',
            bidang_ilmu='Desain Produk',
            tanggal_ba_komite=date(2026, 12, 1),
            nomor_ba_komite='001/BA-K/NPU/XII/2026',
        )
        self.client.force_login(self.user_dosen)
        r_det_lek = self.client.get(reverse('jad_detail', args=[peng_lektor.id]))
        self.assertEqual(r_det_lek.status_code, 200)
        self.assertNotContains(r_det_lek, 'Dokumen Pengajuan Asisten Ahli (7 Link Google Drive')

        # 5. Generate Word JAD tidak menyimpan file fisik ke storage (0 byte), namun arsip tetap bisa diunduh on-the-fly
        r_gen = self.client.post(reverse('jad_generate_doc', args=[peng_lektor.id, 'BA_KOMITE']))
        self.assertEqual(r_gen.status_code, 200)
        dok = DokumenJAD.objects.filter(pengajuan=peng_lektor, jenis_dokumen='BA_KOMITE').first()
        self.assertIsNotNone(dok)
        self.assertFalse(bool(dok.file_dokumen))
        r_re = self.client.get(reverse('jad_unduh_arsip', args=[dok.id]))
        self.assertEqual(r_re.status_code, 200)
        self.assertEqual(r_re['Content-Type'], 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')

        # 6. Aturan Hapus:
        #    - Dosen biasa TIDAK bisa menghapus pengajuan yang sudah DIAJUKAN (tombol tidak muncul & POST ditolak)
        #    - Dosen biasa BISA menghapus pengajuan saat masih DRAFT
        #    - Admin / Tim Penilai AA BISA menghapus pengajuan apa pun (Draft / Diajukan / lainnya) di Panel AA
        self.client.force_login(self.user_tp)
        r_list_tp = self.client.get(reverse('jad_list'))
        self.assertNotContains(r_list_tp, reverse('jad_delete', args=[peng_aa.id]))
        r_del_forbid = self.client.post(reverse('jad_delete', args=[peng_aa.id]))
        self.assertRedirects(r_del_forbid, reverse('jad_detail', args=[peng_aa.id]))
        self.assertTrue(PengajuanJAD.objects.filter(pk=peng_aa.id).exists())

        peng_draft = PengajuanJAD.objects.create(
            dosen=self.dosen_tp,
            jalur='ASISTEN_AHLI',
            jabatan_asal='Tenaga Pengajar',
            jabatan_tujuan='Asisten Ahli',
            bidang_ilmu='Draft Hapus',
            status='DRAFT',
        )
        r_list_tp2 = self.client.get(reverse('jad_list'))
        self.assertContains(r_list_tp2, reverse('jad_delete', args=[peng_draft.id]))
        r_del_draft = self.client.post(
            reverse('jad_delete', args=[peng_draft.id]),
            {'next': reverse('jad_list')},
        )
        self.assertRedirects(r_del_draft, reverse('jad_list'))
        self.assertFalse(PengajuanJAD.objects.filter(pk=peng_draft.id).exists())

        # Tim Penilai AA bisa melihat tombol Hapus di Panel AA & menghapus pengajuan yang sudah DIAJUKAN
        self.client.force_login(self.user_penilai)
        r_panel = self.client.get(reverse('jad_panel_aa') + '?tab=aa')
        self.assertEqual(r_panel.status_code, 200)
        self.assertContains(r_panel, reverse('jad_delete', args=[peng_aa.id]))
        r_del_panel = self.client.post(
            reverse('jad_delete', args=[peng_aa.id]),
            {'next': reverse('jad_panel_aa') + '?tab=aa'},
        )
        self.assertRedirects(r_del_panel, reverse('jad_panel_aa') + '?tab=aa')
        self.assertFalse(PengajuanJAD.objects.filter(pk=peng_aa.id).exists())

    def test_notifikasi_hapus_semua_akun_target_terpisah_dan_auto_hapus_saat_draft_dihapus(self):
        from skp.models import DokumenSKP, Notifikasi, PejabatPenilaiSKP, PengajuanJAD, PeriodeSKP

        admin_u = User.objects.get(username='admin_jad')
        Notifikasi.objects.all().delete()

        # 1. Pembuatan Draft 6 Berkas (AA maupun Lektor) -> notifikasi KHUSUS ke Admin saja, TIDAK ke Validator/Asesor
        self.client.force_login(self.user_tp)
        r_draft_aa = self.client.post(
            reverse('jad_create'),
            {
                'jalur': 'ASISTEN_AHLI',
                'jabatan_asal': 'Tenaga Pengajar',
                'jabatan_tujuan': 'Asisten Ahli',
                'bidang_ilmu': 'Desain Visual',
                'fakultas': 'Teknik Komputer dan Desain',
                'prodi': 'DKV',
                'nama_lengkap': self.dosen_tp.nama_lengkap,
                'karya-TOTAL_FORMS': '1',
                'karya-INITIAL_FORMS': '0',
                'karya-MIN_NUM_FORMS': '0',
                'karya-MAX_NUM_FORMS': '1000',
                'karya-0-jenis_karya': 'Sinta 4',
                'karya-0-judul': 'Artikel Uji',
                'karya-0-identitas_karya': 'Vol 1',
                'karya-0-tautan': 'https://example.com',
            },
        )
        self.assertEqual(r_draft_aa.status_code, 302)
        peng_draft = PengajuanJAD.objects.filter(dosen=self.dosen_tp).order_by('-id').first()
        self.assertTrue(Notifikasi.objects.filter(penerima=admin_u, kategori='JAD_BARU', tautan=f'/admin/jad/{peng_draft.id}/').exists())
        self.assertFalse(Notifikasi.objects.filter(penerima=self.user_penilai).exists())

        # 2. Jika dosen menghapus draft-nya -> notifikasi di Admin OTOMATIS ikut terhapus
        r_del_draft = self.client.post(reverse('jad_delete', args=[peng_draft.id]))
        self.assertEqual(r_del_draft.status_code, 302)
        self.assertFalse(Notifikasi.objects.filter(tautan__startswith=f'/admin/jad/{peng_draft.id}/').exists())

        # 3. Pembuatan / Generate SKP -> notifikasi KHUSUS ke Admin saja, TIDAK ke Validator/Asesor;
        #    saat DokumenSKP / PeriodeSKP dihapus -> notifikasi terkait OTOMATIS terhapus
        PejabatPenilaiSKP.objects.create(nama_lengkap='Dr. Pejabat', nidn='0400999999', jabatan='WR I', aktif=True)
        periode = PeriodeSKP.objects.create(
            dosen=self.dosen_tp,
            nama_periode='SKP Tahun 2026',
            tahun=2026,
            tanggal_mulai=date(2026, 1, 1),
            tanggal_selesai=date(2026, 12, 31),
            status='DIBUKA',
        )
        r_skp = self.client.get(reverse('generate_skp', args=[periode.id]))
        self.assertEqual(r_skp.status_code, 200)
        dok_skp = DokumenSKP.objects.filter(dosen=self.dosen_tp, periode=periode).first()
        self.assertIsNotNone(dok_skp)
        self.assertTrue(Notifikasi.objects.filter(penerima=admin_u, tautan=f'/admin/skp/dokumenskp/{dok_skp.id}/change/').exists())
        self.assertFalse(Notifikasi.objects.filter(penerima=self.user_penilai).exists())

        # Hapus periode -> cascade hapus DokumenSKP -> notifikasi otomatis ikut terhapus
        periode.delete()
        self.assertFalse(Notifikasi.objects.filter(tautan__startswith=f'/admin/skp/dokumenskp/{dok_skp.id}/').exists())

        # 4. Pengajuan AA (7/7 link Drive lengkap) -> notifikasi masuk ke Admin DAN ke Validator/Asesor;
        #    bila dihapus -> notifikasi di Admin & Validator/Asesor OTOMATIS ikut terhapus
        peng_aa = PengajuanJAD.objects.create(
            dosen=self.dosen_tp,
            jalur='ASISTEN_AHLI',
            jabatan_asal='Tenaga Pengajar',
            jabatan_tujuan='Asisten Ahli',
            bidang_ilmu='Studi Visual',
            status='DRAFT',
            link_drive_ba_komite='https://drive.google.com/file/d/n1/view',
            link_drive_pakta_keabsahan='https://drive.google.com/file/d/n2/view',
            link_drive_pakta_validasi='https://drive.google.com/file/d/n3/view',
            link_drive_ba_senat='https://drive.google.com/file/d/n4/view',
            link_drive_surat_pengantar='https://drive.google.com/file/d/n5/view',
            link_drive_pernyataan_pimpinan='https://drive.google.com/file/d/n6/view',
            link_drive_skp='https://drive.google.com/file/d/n7/view',
        )
        self.client.post(reverse('jad_submit_aa', args=[peng_aa.id]))
        self.assertTrue(Notifikasi.objects.filter(penerima=admin_u, kategori='AA_DIAJUKAN').exists())
        self.assertTrue(Notifikasi.objects.filter(penerima=self.user_penilai, kategori='AA_DIAJUKAN').exists())

        peng_aa.delete()
        self.assertFalse(Notifikasi.objects.filter(kategori='AA_DIAJUKAN').exists())

        # 5. Fitur Hapus Notifikasi (1 item & Hapus Semua) untuk semua akun: Dosen, Validator/Asesor, & Admin
        n_d1 = Notifikasi.objects.create(penerima=self.user_tp, judul='Notif Dosen 1', tautan='/dashboard/')
        n_d2 = Notifikasi.objects.create(penerima=self.user_tp, judul='Notif Dosen 2', tautan='/dashboard/')
        n_p1 = Notifikasi.objects.create(penerima=self.user_penilai, judul='Notif Penilai 1', tautan='/jad/panel-aa/')
        n_a1 = Notifikasi.objects.create(penerima=admin_u, judul='Notif Admin 1', tautan='/admin/')
        n_a2 = Notifikasi.objects.create(penerima=admin_u, judul='Notif Admin 2', tautan='/admin/')

        # Dosen hapus 1 notifikasi lalu hapus semua (tidak memengaruhi akun lain)
        self.client.force_login(self.user_tp)
        self.client.post(reverse('hapus_notifikasi', args=[n_d1.id]), {'next': '/dashboard/'})
        self.assertFalse(Notifikasi.objects.filter(pk=n_d1.id).exists())
        self.assertTrue(Notifikasi.objects.filter(pk=n_d2.id).exists())
        self.client.post(reverse('hapus_semua_notifikasi'), {'next': '/dashboard/'})
        self.assertEqual(Notifikasi.objects.filter(penerima=self.user_tp).count(), 0)
        self.assertTrue(Notifikasi.objects.filter(pk=n_p1.id).exists())

        # Validator/Asesor hapus semua notifikasinya
        self.client.force_login(self.user_penilai)
        self.client.post(reverse('hapus_semua_notifikasi'), {'next': '/jad/panel-aa/'})
        self.assertEqual(Notifikasi.objects.filter(penerima=self.user_penilai).count(), 0)

        # Admin hapus 1 notifikasi lalu hapus semua di konteks /admin/
        self.client.post('/admin/login/', {'username': 'admin_jad', 'password': 'AdminPassword#2026', 'next': '/admin/'})
        self.client.post(reverse('admin_hapus_notifikasi', args=[n_a1.id]), {'next': '/admin/'})
        self.assertFalse(Notifikasi.objects.filter(pk=n_a1.id).exists())
        self.assertTrue(Notifikasi.objects.filter(pk=n_a2.id).exists())
        self.client.post(reverse('admin_hapus_semua_notifikasi'), {'next': '/admin/'})
        self.assertEqual(Notifikasi.objects.filter(penerima=admin_u).count(), 0)





