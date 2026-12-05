# Sistem Automasi SKP Dosen

Aplikasi web berbasis Django untuk pengelolaan Sasaran Kinerja Pegawai (SKP) Dosen Universitas Nusa Putra beserta generasi dokumen Word (`.docx`) sesuai format resmi SKP.

## Fitur Utama

1. **Autentikasi Multi-Identitas**: Login menggunakan satu kolom **NIDN / NUPTK / NIP** dengan pencegahan ambiguitas lintas akun dan validasi password Django.
2. **Wajib Ganti Password Awal**: Akun baru maupun akun yang masih berstatus `wajib_ganti_password=True` diarahkan otomatis ke halaman ganti password sebelum mengakses dashboard.
3. **Profil Dosen & Sinkronisasi NIP**: Pembaruan identitas kepegawaian dosen dan sinkronisasi otomatis ke `User.username` apabila NIP berubah.
4. **Periode SKP Otomatis**: Pembuatan periode tahunan otomatis berdasarkan Tanggal Mulai Tugas (TMT) dosen hingga tahun berjalan, terisolasi per dosen.
5. **Manajemen Kegiatan Tridarma & Penunjang**: CRUD kegiatan pada kategori Pengajaran, Penelitian, Pengabdian, dan Penunjang dengan pengelompokan Hasil Kerja Utama / Tambahan serta unggah file bukti dukung.
6. **Rekap SKP & Pejabat Penilai**: Ringkasan kegiatan per periode yang memisahkan hasil kerja utama dan tambahan, serta pengaturan Pejabat Penilai SKP aktif melalui Django Admin.
7. **Generator Dokumen Word SKP**: Mengisi template Word 7 halaman (`SKP_Template.docx`) dengan tetap menjaga struktur tabel, merge cells, paragraf, dan layout asli.
8. **Riwayat & Unduhan Aman**: Penyimpanan riwayat dokumen per dosen dengan pembatasan akses unduhan hanya untuk pemilik dokumen.

## Struktur Proyek

```text
Sistem Automasi SKP New/
├── manage.py
├── config/
│   ├── settings.py
│   ├── urls.py
│   ├── asgi.py
│   └── wsgi.py
├── skp/
│   ├── admin.py
│   ├── docx_generator.py
│   ├── forms.py
│   ├── models.py
│   ├── tests.py
│   ├── urls.py
│   ├── views.py
│   ├── management/commands/
│   ├── migrations/
│   └── templates/skp/
├── media/
├── requirements.txt
├── README.md
└── PETUNJUK_INSTALASI.txt
```
