import shutil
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
            self.assertRedirects(resp, reverse('ganti_password'))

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
        self.assertRedirects(resp, reverse('ganti_password'))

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
        self.assertRedirects(resp, reverse('ganti_password'))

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
        # Sebelum ganti password, dashboard harus mengarahkan ke ganti_password
        resp_dash = self.client.get(reverse('dashboard'))
        self.assertRedirects(resp_dash, reverse('ganti_password'))

        # Password lemah/tidak cocok harus ditolak
        resp_bad = self.client.post(
            reverse('ganti_password'),
            {'password_baru': '12345', 'konfirmasi_password': '12345'},
        )
        self.assertEqual(resp_bad.status_code, 200)

        # Ganti password valid -> session tetap aktif & redirect dashboard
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

        # Cek Riwayat & Unduh Dokumen milik sendiri
        resp_riwayat = self.client.get(reverse('riwayat_dokumen'))
        self.assertEqual(resp_riwayat.status_code, 200)
        self.assertContains(resp_riwayat, dok.nama_file)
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
        judul = 'Sasaran Kinerja Pegawai (SKP) Dosen Universitas Nusa Putra'
        judul_admin = 'SKP Dosen Universitas Nusa Putra (Admin)'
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
        self.assertContains(resp_admin_index, 'Selamat Datang')
        self.assertNotContains(resp_admin_index, 'Dashboard Admin')
        self.assertNotContains(resp_admin_index, 'Selamat datang,')
        self.assertContains(resp_admin_index, 'card-skp')
        self.assertContains(resp_admin_index, 'stat-value')
        self.assertContains(resp_admin_index, 'Daftar Pengelolaan Data SKP')
        self.assertContains(resp_admin_index, 'Aktivitas Terbaru')
        self.assertContains(resp_admin_index, 'navbar-skp')
        self.assertContains(resp_admin_index, '#7E1A4C')
        self.assertContains(resp_admin_index, 'skpPageLoader')
        self.assertNotContains(resp_admin_index, 'skpLoaderUntil')
        self.assertContains(resp_admin_index, reverse('admin:skp_dosen_changelist'))

        # Dashboard admin hanya menjalankan maksimal 3 query total (auth, ringkasan+pejabat tunggal, log)
        self.assertLessEqual(len(queries), 3)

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

        # PejabatPenilaiSKP list tidak menjalankan COUNT(*) ganda
        with CaptureQueriesContext(connection) as pejabat_queries:
            resp_pejabat = self.client.get(reverse('admin:skp_pejabatpenilaiskp_changelist'))
        self.assertEqual(resp_pejabat.status_code, 200)
        self.assertLessEqual(len(pejabat_queries), 3)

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
        # Total seluruh query pada halaman dashboard user maksimal 3 (auth+dosen, periode, agregasi+dokumen)
        self.assertLessEqual(len(queries), 3)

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


