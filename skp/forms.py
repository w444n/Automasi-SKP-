from datetime import date
from pathlib import Path

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q

from .models import Dosen, KegiatanDosen

ALLOWED_BUKTI_EXTENSIONS = {
    '.pdf', '.doc', '.docx', '.xls', '.xlsx', '.jpg', '.jpeg', '.png'
}
MAX_BUKTI_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB


class LoginDosenForm(forms.Form):
    """Form login portal bersama untuk dosen (NIDN/NUPTK/NIP) dan admin (username)."""

    identifier = forms.CharField(
        label='NIDN / NUPTK / NIP / Username',
        max_length=50,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Masukkan NIDN, NUPTK, NIP, atau Username Admin',
            'autofocus': True,
            'autocomplete': 'username',
        }),
    )

    password = forms.CharField(
        label='Password',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Masukkan password Anda',
            'autocomplete': 'current-password',
        }),
    )

    def clean_identifier(self):
        value = (self.cleaned_data.get('identifier') or '').strip()
        if not value:
            raise ValidationError('NIDN, NUPTK, NIP, atau Username wajib diisi.')
        return value


class GantiPasswordForm(forms.Form):
    """Form ganti password wajib pada login pertama."""

    password_baru = forms.CharField(
        label='Password Baru',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Masukkan password baru',
            'autocomplete': 'new-password',
        }),
    )

    konfirmasi_password = forms.CharField(
        label='Konfirmasi Password Baru',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Ulangi password baru',
            'autocomplete': 'new-password',
        }),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean(self):
        cleaned = super().clean()
        password_baru = cleaned.get('password_baru')
        konfirmasi = cleaned.get('konfirmasi_password')

        if password_baru and konfirmasi and password_baru != konfirmasi:
            raise ValidationError('Konfirmasi password tidak cocok.')

        if password_baru:
            validate_password(password_baru, user=self.user)

        return cleaned


class ProfilDosenForm(forms.ModelForm):
    """Form pembaruan profil dan kepegawaian dosen."""

    class Meta:
        model = Dosen
        fields = [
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
        ]
        labels = {
            'nama_lengkap': 'Nama Lengkap & Gelar',
            'nip': 'NIP',
            'nidn': 'NIDN',
            'nuptk': 'NUPTK',
            'email': 'Email',
            'kode_prodi': 'Kode Program Studi',
            'homebase_prodi': 'Homebase / Program Studi',
            'pangkat_golongan': 'Pangkat / Golongan',
            'jabatan_fungsional': 'Jabatan Fungsional',
            'tmt': 'Tanggal Mulai Tugas (TMT)',
        }
        widgets = {
            'nama_lengkap': forms.TextInput(attrs={'class': 'form-control'}),
            'nip': forms.TextInput(attrs={'class': 'form-control'}),
            'nidn': forms.TextInput(attrs={'class': 'form-control'}),
            'nuptk': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'kode_prodi': forms.TextInput(attrs={'class': 'form-control'}),
            'homebase_prodi': forms.TextInput(attrs={'class': 'form-control'}),
            'pangkat_golongan': forms.TextInput(attrs={'class': 'form-control'}),
            'jabatan_fungsional': forms.TextInput(attrs={'class': 'form-control'}),
            'tmt': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
        }

    @staticmethod
    def _clean_nullable_text(value):
        cleaned = (value or '').strip()
        return cleaned if cleaned else None

    def clean_nip(self):
        return self._clean_nullable_text(self.cleaned_data.get('nip'))

    def clean_nidn(self):
        return self._clean_nullable_text(self.cleaned_data.get('nidn'))

    def clean_nuptk(self):
        return self._clean_nullable_text(self.cleaned_data.get('nuptk'))

    def clean_email(self):
        return self._clean_nullable_text(self.cleaned_data.get('email'))

    def clean_tmt(self):
        tmt = self.cleaned_data.get('tmt')
        if tmt and tmt > date.today():
            raise ValidationError('TMT tidak boleh melebihi tanggal hari ini.')
        return tmt

    def clean(self):
        cleaned = super().clean()
        User = get_user_model()
        dosen_pk = self.instance.pk if self.instance else None
        user_pk = self.instance.user_id if self.instance else None

        nip = cleaned.get('nip')
        nidn = cleaned.get('nidn')
        nuptk = cleaned.get('nuptk')

        # Cek duplikasi NIP pada username Django User yang terhubung.
        if nip:
            user_conflict = User.objects.filter(username=nip)
            if user_pk:
                user_conflict = user_conflict.exclude(pk=user_pk)
            if user_conflict.exists():
                self.add_error(
                    'nip',
                    'NIP ini sudah digunakan sebagai username akun lain.',
                )

        # Cek duplikasi lintas field identitas terhadap dosen lain dalam 1 query tunggal.
        identities = [
            (field_name, label, cleaned.get(field_name))
            for field_name, label in [('nip', 'NIP'), ('nidn', 'NIDN'), ('nuptk', 'NUPTK')]
            if cleaned.get(field_name)
        ]
        if identities:
            unique_vals = {val for _, _, val in identities}
            qs = Dosen.objects.filter(
                Q(nip__in=unique_vals) | Q(nidn__in=unique_vals) | Q(nuptk__in=unique_vals)
            ).only('nip', 'nidn', 'nuptk')
            if dosen_pk:
                qs = qs.exclude(pk=dosen_pk)
            existing_vals = set()
            for row in qs:
                if row.nip:
                    existing_vals.add(row.nip)
                if row.nidn:
                    existing_vals.add(row.nidn)
                if row.nuptk:
                    existing_vals.add(row.nuptk)
            for field_name, label, val in identities:
                if val in existing_vals:
                    self.add_error(
                        field_name,
                        f'{label} sudah terdaftar pada data dosen lain.',
                    )

        return cleaned

    def save(self, commit=True):
        old_nip = None
        if self.instance and self.instance.pk:
            old_nip = Dosen.objects.filter(pk=self.instance.pk).values_list('nip', flat=True).first()

        with transaction.atomic():
            dosen = super().save(commit=commit)
            if commit and dosen.user_id:
                user = dosen.user
                changed_fields = []
                if dosen.nip and dosen.nip != old_nip and user.username != dosen.nip:
                    user.username = dosen.nip
                    changed_fields.append('username')
                first_name = (dosen.nama_lengkap or '')[:150]
                if user.first_name != first_name:
                    user.first_name = first_name
                    changed_fields.append('first_name')
                email = dosen.email or ''
                if user.email != email:
                    user.email = email
                    changed_fields.append('email')
                if changed_fields:
                    user.save(update_fields=changed_fields)
        return dosen


class KegiatanDosenForm(forms.ModelForm):
    """Form tambah dan edit kegiatan dosen sesuai spesifikasi per kategori SKP."""

    KATEGORI_FIELD_SPEC = {
        'PENGAJARAN': [
            (
                'periode_genap',
                'Periode Genap',
                forms.TextInput,
                {'class': 'form-control', 'placeholder': 'Judul kegiatan / mata kuliah periode Genap'},
                False,
            ),
            (
                'periode_ganjil',
                'Periode Ganjil',
                forms.TextInput,
                {'class': 'form-control', 'placeholder': 'Judul kegiatan / mata kuliah periode Ganjil'},
                False,
            ),
            (
                'uraian_genap',
                'Uraian Kegiatan Perkuliahan & Capaian Pembelajaran Matakuliah (CPMK)',
                forms.Textarea,
                {'class': 'form-control', 'rows': 4, 'placeholder': 'Uraian kegiatan perkuliahan & CPMK periode Genap'},
                False,
            ),
            (
                'uraian_ganjil',
                'Uraian Kegiatan Perkuliahan & Capaian Pembelajaran Matakuliah (CPMK)',
                forms.Textarea,
                {'class': 'form-control', 'rows': 4, 'placeholder': 'Uraian kegiatan perkuliahan & CPMK periode Ganjil'},
                False,
            ),
        ],
        'PENELITIAN': [
            (
                'judul_kegiatan',
                'Judul Kegiatan',
                forms.TextInput,
                {'class': 'form-control', 'placeholder': 'Masukkan judul kegiatan penelitian'},
                True,
            ),
            (
                'judul_jurnal',
                'Judul Jurnal/Artikel',
                forms.TextInput,
                {'class': 'form-control', 'placeholder': 'Masukkan judul jurnal atau artikel'},
                True,
            ),
            (
                'indeks_jurnal',
                'Index / Akreditasi Jurnal',
                forms.TextInput,
                {'class': 'form-control', 'placeholder': 'Contoh: Sinta 2 / Scopus Q2'},
                False,
            ),
            (
                'tautan_bukti',
                'Bukti Pendukung Tautan Jurnal/Artikel',
                forms.TextInput,
                {'class': 'form-control', 'placeholder': 'https://...'},
                False,
            ),
        ],
        'PENGABDIAN': [
            (
                'judul_kegiatan',
                'Judul Kegiatan',
                forms.TextInput,
                {'class': 'form-control', 'placeholder': 'Masukkan judul kegiatan pengabdian'},
                True,
            ),
            (
                'uraian_kegiatan',
                'Uraian Kegiatan & Lokasi',
                forms.Textarea,
                {'class': 'form-control', 'rows': 4, 'placeholder': 'Jelaskan uraian kegiatan dan lokasi pengabdian'},
                True,
            ),
            (
                'tahun_kegiatan',
                'Tahun Kegiatan',
                forms.TextInput,
                {'class': 'form-control', 'placeholder': 'Contoh: 2026'},
                False,
            ),
            (
                'nomor_sk',
                'Nomor SK Penugasan',
                forms.TextInput,
                {'class': 'form-control', 'placeholder': 'Masukkan nomor SK penugasan'},
                False,
            ),
        ],
        'PENUNJANG': [
            (
                'judul_kegiatan',
                'Judul Kegiatan/Organisasi',
                forms.TextInput,
                {'class': 'form-control', 'placeholder': 'Masukkan judul kegiatan atau nama organisasi'},
                True,
            ),
            (
                'profesi_peran',
                'Profesi/Peran',
                forms.TextInput,
                {'class': 'form-control', 'placeholder': 'Contoh: Anggota / Pengurus / Narasumber'},
                False,
            ),
            (
                'nomor_sk',
                'Nomor SK Penugasan/Keanggotaan',
                forms.TextInput,
                {'class': 'form-control', 'placeholder': 'Masukkan nomor SK penugasan atau keanggotaan'},
                False,
            ),
        ],
    }

    class Meta:
        model = KegiatanDosen
        fields = [
            'periode_genap',
            'periode_ganjil',
            'uraian_genap',
            'uraian_ganjil',
            'judul_kegiatan',
            'judul_jurnal',
            'indeks_jurnal',
            'tautan_bukti',
            'uraian_kegiatan',
            'tahun_kegiatan',
            'nomor_sk',
            'profesi_peran',
        ]

    def __init__(self, *args, kategori_awal=None, periode=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.periode = periode
        self.kategori_aktif = (
            kategori_awal
            or (self.instance.kategori if self.instance and self.instance.pk else None)
            or 'PENGAJARAN'
        ).upper()

        specs = self.KATEGORI_FIELD_SPEC.get(self.kategori_aktif, self.KATEGORI_FIELD_SPEC['PENGAJARAN'])
        allowed_names = [item[0] for item in specs]
        for field_name in list(self.fields.keys()):
            if field_name not in allowed_names:
                del self.fields[field_name]

        reordered = {}
        for field_name, label, widget_cls, attrs, is_required in specs:
            field = self.fields[field_name]
            field.label = label
            field.required = is_required
            field.widget = widget_cls(attrs=attrs)
            reordered[field_name] = field
        self.fields = reordered

    def clean(self):
        cleaned = super().clean()
        for field_name, val in list(cleaned.items()):
            if isinstance(val, str):
                cleaned[field_name] = val.strip()

        if self.kategori_aktif == 'PENGAJARAN':
            genap = cleaned.get('periode_genap')
            ganjil = cleaned.get('periode_ganjil')
            uraian_genap = cleaned.get('uraian_genap')
            uraian_ganjil = cleaned.get('uraian_ganjil')
            if not any([genap, ganjil, uraian_genap, uraian_ganjil]):
                raise ValidationError(
                    'Minimal salah satu isian Periode Genap atau Periode Ganjil wajib diisi.'
                )

        return cleaned

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.kategori = self.kategori_aktif
        instance.kelompok_hasil = 'TAMBAHAN' if self.kategori_aktif == 'PENUNJANG' else 'UTAMA'

        if self.kategori_aktif == 'PENGAJARAN':
            genap = (instance.periode_genap or '').strip()
            ganjil = (instance.periode_ganjil or '').strip()
            u_genap = (instance.uraian_genap or '').strip()
            u_ganjil = (instance.uraian_ganjil or '').strip()

            judul_parts = []
            if genap:
                judul_parts.append(f'Genap: {genap}')
            if ganjil:
                judul_parts.append(f'Ganjil: {ganjil}')
            instance.judul_kegiatan = (' | '.join(judul_parts) or 'Kegiatan Pengajaran')[:255]

            uraian_parts = []
            if u_genap:
                uraian_parts.append(f'Periode Genap: {u_genap}')
            if u_ganjil:
                uraian_parts.append(f'Periode Ganjil: {u_ganjil}')
            instance.uraian_kegiatan = '\n'.join(uraian_parts)
            instance.detail_tambahan = {
                'periode_genap': genap,
                'uraian_genap': u_genap,
                'periode_ganjil': ganjil,
                'uraian_ganjil': u_ganjil,
            }

        elif self.kategori_aktif == 'PENELITIAN':
            jurnal = (instance.judul_jurnal or '').strip()
            indeks = (instance.indeks_jurnal or '').strip()
            tautan = (instance.tautan_bukti or '').strip()
            uraian_parts = []
            if jurnal:
                uraian_parts.append(f'Judul Jurnal/Artikel: {jurnal}')
            if indeks:
                uraian_parts.append(f'Index / Akreditasi Jurnal: {indeks}')
            instance.uraian_kegiatan = '\n'.join(uraian_parts)
            instance.bukti_dukung = tautan
            instance.detail_tambahan = {
                'judul_jurnal': jurnal,
                'indeks_jurnal': indeks,
                'tautan_bukti': tautan,
            }

        elif self.kategori_aktif == 'PENGABDIAN':
            tahun = (instance.tahun_kegiatan or '').strip()
            no_sk = (instance.nomor_sk or '').strip()
            instance.bukti_dukung = no_sk
            instance.detail_tambahan = {
                'tahun_kegiatan': tahun,
                'nomor_sk': no_sk,
            }

        elif self.kategori_aktif == 'PENUNJANG':
            peran = (instance.profesi_peran or '').strip()
            no_sk = (instance.nomor_sk or '').strip()
            instance.uraian_kegiatan = f'Profesi/Peran: {peran}' if peran else ''
            instance.bukti_dukung = no_sk
            instance.detail_tambahan = {
                'profesi_peran': peran,
                'nomor_sk': no_sk,
            }

        if commit:
            instance.save()
            self.save_m2m()
        return instance
