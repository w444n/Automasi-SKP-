from datetime import date

from django import forms
from django.forms import inlineformset_factory

from .models import (
    Dosen,
    ItemKonversiKinerjaAA,
    ItemPAKPrestasiAA,
    KaryaIlmiahJAD,
    PengajuanJAD,
)


class PengajuanJADForm(forms.ModelForm):
    """
    Form pengajuan JAD untuk jalur Lektor ke Atas maupun Asisten Ahli.
    Memuat field profil dosen yang sering perlu dilengkapi/dicek agar langsung sinkron
    saat generate berkas Word.
    """

    # Field data diri dosen yang bisa diperbarui langsung dari form pengajuan
    nama_lengkap = forms.CharField(
        label='Nama Lengkap & Gelar',
        max_length=255,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    nip = forms.CharField(
        label='NIP',
        max_length=50,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Kosongkan atau isi - jika tidak ada'}),
    )
    nidn = forms.CharField(
        label='NIDN',
        max_length=30,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    nuptk = forms.CharField(
        label='NUPTK',
        max_length=30,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    status_dosen_tetap = forms.CharField(
        label='Status Dosen Tetap',
        max_length=50,
        required=False,
        initial='Non PNS',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Contoh: Non PNS / PNS'}),
    )
    jenis_kelamin = forms.ChoiceField(
        label='Jenis Kelamin',
        required=False,
        choices=[('', '-- Pilih --')] + list(Dosen.JENIS_KELAMIN_CHOICES),
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    tempat_lahir = forms.CharField(
        label='Tempat Lahir',
        max_length=120,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Contoh: Bandung'}),
    )
    tanggal_lahir = forms.DateField(
        label='Tanggal Lahir',
        required=False,
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}, format='%Y-%m-%d'),
    )
    pangkat_golongan = forms.CharField(
        label='Pangkat / Golongan Ruang',
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Contoh: Penata Muda Tk. I, III/b'}),
    )
    tmt_pangkat_golongan = forms.DateField(
        label='TMT Pangkat / Golongan',
        required=False,
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}, format='%Y-%m-%d'),
    )
    tmt_jabatan_fungsional = forms.DateField(
        label='TMT Jabatan Fungsional Saat Ini',
        required=False,
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}, format='%Y-%m-%d'),
    )
    pendidikan_tertinggi = forms.CharField(
        label='Pendidikan Tertinggi',
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Contoh: Magister (S2) / S2 Desain'}),
    )
    tahun_lulus_tertinggi = forms.CharField(
        label='Tahun Lulus Pendidikan Tertinggi',
        max_length=10,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Contoh: 2020'}),
    )

    class Meta:
        model = PengajuanJAD
        fields = [
            'jalur',
            'jabatan_asal',
            'jabatan_tujuan',
            'bidang_ilmu',
            'fakultas',
            'prodi',
            'tanggal_ba_komite',
            'tanggal_pakta_keabsahan',
            'tanggal_pakta_validasi',
            'tanggal_ba_senat',
            'tanggal_surat_pengantar',
            'tanggal_pernyataan_pimpinan',
            'nomor_ba_senat_fakultas',
            'tanggal_ba_senat_fakultas',
            'nomor_ba_komite',
            'nomor_ba_senat',
            'nomor_sper_validasi',
            'nomor_sper_pimpinan',
            'nomor_surat_pengantar',
            'proporsi_penelitian',
            'link_drive_berkas_pendukung',
        ]
        widgets = {
            'jalur': forms.Select(attrs={'class': 'form-select'}),
            'jabatan_asal': forms.TextInput(attrs={'class': 'form-control'}),
            'jabatan_tujuan': forms.Select(attrs={'class': 'form-select'}),
            'bidang_ilmu': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Contoh: Desain Produk dan Material / Studi Visual'}),
            'fakultas': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Contoh: Teknik Komputer dan Desain'}),
            'prodi': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Contoh: Desain Komunikasi Visual'}),
            'tanggal_ba_komite': forms.DateInput(attrs={'type': 'date', 'class': 'form-control jad-doc-date'}, format='%Y-%m-%d'),
            'tanggal_pakta_keabsahan': forms.DateInput(attrs={'type': 'date', 'class': 'form-control jad-doc-date'}, format='%Y-%m-%d'),
            'tanggal_pakta_validasi': forms.DateInput(attrs={'type': 'date', 'class': 'form-control jad-doc-date'}, format='%Y-%m-%d'),
            'tanggal_ba_senat': forms.DateInput(attrs={'type': 'date', 'class': 'form-control jad-doc-date'}, format='%Y-%m-%d'),
            'tanggal_surat_pengantar': forms.DateInput(attrs={'type': 'date', 'class': 'form-control jad-doc-date'}, format='%Y-%m-%d'),
            'tanggal_pernyataan_pimpinan': forms.DateInput(attrs={'type': 'date', 'class': 'form-control jad-doc-date'}, format='%Y-%m-%d'),
            'tanggal_ba_senat_fakultas': forms.DateInput(attrs={'type': 'date', 'class': 'form-control jad-doc-date'}, format='%Y-%m-%d'),
            'nomor_ba_senat_fakultas': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Kosongkan untuk default ..../BA/NPU/...'}),
            'nomor_ba_komite': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Kosongkan untuk default ..../BA-K/NPU/...'}),
            'nomor_ba_senat': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Kosongkan untuk default ..../BA/NPU/...'}),
            'nomor_sper_validasi': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Kosongkan untuk default ..../Sper-PI/NPU/...'}),
            'nomor_sper_pimpinan': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Kosongkan untuk default ..../Sper-PI/NPU/...'}),
            'nomor_surat_pengantar': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Kosongkan untuk default ..../Spn/NPU/...'}),
            'proporsi_penelitian': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '40%'}),
            'link_drive_berkas_pendukung': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://drive.google.com/... (Opsional)'}),
        }

    ADMIN_ONLY_FIELDS = (
        'tanggal_ba_komite',
        'tanggal_pakta_keabsahan',
        'tanggal_pakta_validasi',
        'tanggal_ba_senat',
        'tanggal_surat_pengantar',
        'tanggal_pernyataan_pimpinan',
        'tanggal_ba_senat_fakultas',
        'nomor_ba_senat_fakultas',
        'nomor_ba_komite',
        'nomor_ba_senat',
        'nomor_sper_validasi',
        'nomor_sper_pimpinan',
        'nomor_surat_pengantar',
        'proporsi_penelitian',
        'link_drive_berkas_pendukung',
    )

    def __init__(self, *args, dosen=None, is_admin=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.is_admin = bool(is_admin)
        self.dosen_obj = dosen or (self.instance.dosen if self.instance and self.instance.pk else None)

        if not self.is_admin:
            for fname in self.ADMIN_ONLY_FIELDS:
                self.fields.pop(fname, None)

        self.allowed_tujuan = None
        if not self.is_admin and self.dosen_obj:
            allowed = list(self.dosen_obj.jenjang_tujuan_tersedia)
            if self.instance and self.instance.pk and self.instance.jabatan_tujuan:
                if self.instance.jabatan_tujuan not in allowed:
                    allowed.insert(0, self.instance.jabatan_tujuan)
            self.allowed_tujuan = allowed
            self.fields['jabatan_tujuan'].choices = [(j, j) for j in allowed]
            allowed_jalur = []
            if 'Asisten Ahli' in allowed:
                allowed_jalur.append(('ASISTEN_AHLI', 'Asisten Ahli (Internal PTS — SK Rektor)'))
            if any(j != 'Asisten Ahli' for j in allowed):
                allowed_jalur.append(('LEKTOR_KE_ATAS', 'Lektor / Lektor Kepala / Profesor/Guru Besar (JAD PDDIKTI)'))
            if allowed_jalur:
                self.fields['jalur'].choices = allowed_jalur

        if self.dosen_obj and not self.is_bound:
            d = self.dosen_obj
            self.fields['nama_lengkap'].initial = d.nama_lengkap
            self.fields['nip'].initial = d.nip or ''
            self.fields['nidn'].initial = d.nidn or ''
            self.fields['nuptk'].initial = d.nuptk or ''
            self.fields['status_dosen_tetap'].initial = d.status_dosen_tetap or 'Non PNS'
            self.fields['jenis_kelamin'].initial = d.jenis_kelamin or ''
            self.fields['tempat_lahir'].initial = d.tempat_lahir or ''
            self.fields['tanggal_lahir'].initial = d.tanggal_lahir
            self.fields['pangkat_golongan'].initial = d.pangkat_golongan or ''
            self.fields['tmt_pangkat_golongan'].initial = d.tmt_pangkat_golongan
            self.fields['tmt_jabatan_fungsional'].initial = d.tmt_jabatan_fungsional
            self.fields['pendidikan_tertinggi'].initial = d.pendidikan_tertinggi or ''
            self.fields['tahun_lulus_tertinggi'].initial = d.tahun_lulus_tertinggi or ''

            if not self.instance.pk:
                today = date.today()
                jab_now = d.jabatan_normalisasi
                if self.allowed_tujuan:
                    jab_next = self.allowed_tujuan[0]
                else:
                    jab_next = Dosen.JABATAN_NEXT_MAP.get(jab_now) or 'Lektor'
                self.fields['jabatan_asal'].initial = jab_now
                self.fields['jabatan_tujuan'].initial = jab_next
                self.fields['jalur'].initial = 'ASISTEN_AHLI' if jab_next == 'Asisten Ahli' else 'LEKTOR_KE_ATAS'
                self.fields['bidang_ilmu'].initial = d.bidang_ilmu or ''
                self.fields['fakultas'].initial = d.fakultas or ''
                self.fields['prodi'].initial = d.homebase_prodi or ''
                for fname in (
                    'tanggal_ba_komite', 'tanggal_pakta_keabsahan', 'tanggal_pakta_validasi',
                    'tanggal_ba_senat', 'tanggal_surat_pengantar', 'tanggal_pernyataan_pimpinan',
                    'tanggal_ba_senat_fakultas',
                ):
                    if fname in self.fields:
                        self.fields[fname].initial = today

    def clean(self):
        cleaned = super().clean()
        jalur = cleaned.get('jalur')
        jab_tujuan = cleaned.get('jabatan_tujuan')

        if self.allowed_tujuan is not None:
            if not self.allowed_tujuan:
                raise forms.ValidationError(
                    'Anda sudah menduduki jenjang jabatan akademik tertinggi (Profesor/Guru Besar).'
                )
            if jab_tujuan and jab_tujuan not in self.allowed_tujuan:
                raise forms.ValidationError(
                    f'Jenjang tujuan {jab_tujuan} tidak tersedia untuk jabatan akademik Anda saat ini.'
                )

        if jab_tujuan == 'Asisten Ahli':
            cleaned['jalur'] = 'ASISTEN_AHLI'
        elif jab_tujuan:
            cleaned['jalur'] = 'LEKTOR_KE_ATAS'
        elif jalur == 'ASISTEN_AHLI':
            cleaned['jabatan_tujuan'] = 'Asisten Ahli'
        elif jalur == 'LEKTOR_KE_ATAS' and jab_tujuan == 'Asisten Ahli':
            cleaned['jabatan_tujuan'] = 'Lektor'
        return cleaned

    def sync_dosen_profile(self, dosen):
        """Menyimpan pembaruan profil JAD dosen dari form pengajuan tanpa menyentuh TMT SKP."""
        cd = self.cleaned_data
        changed = []
        mapping = {
            'nama_lengkap': (cd.get('nama_lengkap') or dosen.nama_lengkap).strip(),
            'status_dosen_tetap': (cd.get('status_dosen_tetap') or 'Non PNS').strip(),
            'jenis_kelamin': cd.get('jenis_kelamin') or '',
            'tempat_lahir': (cd.get('tempat_lahir') or '').strip(),
            'tanggal_lahir': cd.get('tanggal_lahir'),
            'pangkat_golongan': (cd.get('pangkat_golongan') or '').strip() or None,
            'tmt_pangkat_golongan': cd.get('tmt_pangkat_golongan'),
            'tmt_jabatan_fungsional': cd.get('tmt_jabatan_fungsional'),
            'pendidikan_tertinggi': (cd.get('pendidikan_tertinggi') or '').strip(),
            'tahun_lulus_tertinggi': (cd.get('tahun_lulus_tertinggi') or '').strip(),
            'bidang_ilmu': (cd.get('bidang_ilmu') or '').strip(),
            'fakultas': (cd.get('fakultas') or '').strip(),
            'homebase_prodi': (cd.get('prodi') or '').strip() or dosen.homebase_prodi,
        }
        # Field unique (nip, nidn, nuptk) hanya diupdate jika tidak konflik dengan dosen lain
        for uf in ('nip', 'nidn', 'nuptk'):
            val = (cd.get(uf) or '').strip()
            val = None if val in ('', '-') else val
            if val != getattr(dosen, uf):
                if val is None or not Dosen.objects.exclude(pk=dosen.pk).filter(**{uf: val}).exists():
                    mapping[uf] = val

        for field, val in mapping.items():
            if getattr(dosen, field) != val:
                setattr(dosen, field, val)
                changed.append(field)
        if changed:
            dosen.save(update_fields=changed + ['updated_at'])


class KaryaIlmiahJADForm(forms.ModelForm):
    class Meta:
        model = KaryaIlmiahJAD
        fields = ['jenis_karya', 'judul', 'identitas_karya', 'tautan']
        widgets = {
            'jenis_karya': forms.TextInput(attrs={'class': 'form-control form-control-sm', 'placeholder': 'Jurnal Nasional Sinta 4'}),
            'judul': forms.Textarea(attrs={'class': 'form-control form-control-sm', 'rows': 2, 'placeholder': 'Judul artikel / karya ilmiah'}),
            'identitas_karya': forms.Textarea(attrs={'class': 'form-control form-control-sm', 'rows': 2, 'placeholder': 'Nama Jurnal, Vol., No., Tanggal Terbit'}),
            'tautan': forms.TextInput(attrs={'class': 'form-control form-control-sm', 'placeholder': 'https://...'}),
        }


KaryaIlmiahFormSet = inlineformset_factory(
    PengajuanJAD,
    KaryaIlmiahJAD,
    form=KaryaIlmiahJADForm,
    extra=1,
    can_delete=True,
)


class UploadDokumenAAForm(forms.ModelForm):
    """
    Form pengisian 7 Link Google Drive dokumen pengajuan khusus Tenaga Pengajar -> Asisten Ahli
    (6 berkas draft JAD + 1 dokumen SKP). Boleh disimpan bertahap saat Draft/Revisi,
    namun wajib lengkap semua 7 link sebelum klik Ajukan.
    """

    class Meta:
        model = PengajuanJAD
        fields = [
            'link_drive_ba_komite',
            'link_drive_pakta_keabsahan',
            'link_drive_pakta_validasi',
            'link_drive_ba_senat',
            'link_drive_surat_pengantar',
            'link_drive_pernyataan_pimpinan',
            'link_drive_skp',
        ]
        widgets = {
            fname: forms.URLInput(attrs={
                'class': 'form-control form-control-sm',
                'placeholder': 'https://drive.google.com/file/d/.../view',
            })
            for fname, _ in PengajuanJAD.AA_DOKUMEN_DRIVE_FIELDS
        }

    def clean(self):
        cleaned = super().clean()
        for fname, _ in PengajuanJAD.AA_DOKUMEN_DRIVE_FIELDS:
            val = (cleaned.get(fname) or '').strip()
            if val and not (val.startswith('https://') or val.startswith('http://')):
                self.add_error(fname, 'Link harus diawali dengan https:// (contoh: https://drive.google.com/...).')
            cleaned[fname] = val
        return cleaned


class PenilaianAAForm(forms.ModelForm):
    """Form validasi, penilaian PAK, dan penetapan SK Asisten Ahli (akses 4 akun)."""

    sinkron_profil_sk = forms.BooleanField(
        required=False,
        initial=True,
        label='Saat status SK Terbit, otomatis perbarui Jabatan Fungsional dosen menjadi Asisten Ahli & simpan TMT JAD baru',
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )

    class Meta:
        model = PengajuanJAD
        fields = [
            'status',
            'catatan_penilai',
            'masa_kerja_jabatan',
            'periode_konversi',
            'masa_penilaian_ak',
            'proporsi_penelitian_aa',
            'kesimpulan_pak_prestasi',
            'ak_pendidikan_formal',
            'ak_minimal_jenjang',
            'nomor_konversi_ak',
            'nomor_pak_kumulatif',
            'nomor_sk_rektor',
            'nomor_ba_senat',
            'tanggal_pak_prestasi',
            'tanggal_konversi_ak',
            'tanggal_akumulasi_ak',
            'tanggal_sk_rektor',
            'tanggal_ba_senat',
            'tmt_sk_aa',
            'link_drive_sk_aa',
        ]
        widgets = {
            'status': forms.Select(attrs={'class': 'form-select'}),
            'catatan_penilai': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Catatan validasi / masukan revisi / keterangan penetapan'}),
            'masa_kerja_jabatan': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Contoh: 0 Bulan 0 Tahun'}),
            'periode_konversi': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Contoh: 01 Januari 2025 s.d. 01 Desember 2025'}),
            'masa_penilaian_ak': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Contoh: 02 September 2024 s/d 31 Mei 2026'}),
            'proporsi_penelitian_aa': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Contoh: 20.83%'}),
            'kesimpulan_pak_prestasi': forms.TextInput(attrs={'class': 'form-control'}),
            'ak_pendidikan_formal': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'ak_minimal_jenjang': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'nomor_konversi_ak': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Kosongkan untuk default ..../AK-1/UNP/...'}),
            'nomor_pak_kumulatif': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Contoh: 002/PAK-JAD/NPU/VI/2026'}),
            'nomor_sk_rektor': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Kosongkan untuk default ....../SK/JF/NPU/...'}),
            'nomor_ba_senat': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Contoh: 016/BA-SENAT/NPU/VI/2026'}),
            'tanggal_pak_prestasi': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}, format='%Y-%m-%d'),
            'tanggal_konversi_ak': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}, format='%Y-%m-%d'),
            'tanggal_akumulasi_ak': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}, format='%Y-%m-%d'),
            'tanggal_sk_rektor': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}, format='%Y-%m-%d'),
            'tanggal_ba_senat': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}, format='%Y-%m-%d'),
            'tmt_sk_aa': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}, format='%Y-%m-%d'),
            'link_drive_sk_aa': forms.URLInput(attrs={
                'class': 'form-control',
                'placeholder': 'https://drive.google.com/file/d/.../view (Link Google Drive SK AA)',
            }),
        }

    def __init__(self, *args, is_admin=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.is_admin = bool(is_admin)
        if not self.is_admin:
            self.fields.pop('link_drive_sk_aa', None)

    def clean_link_drive_sk_aa(self):
        url = (self.cleaned_data.get('link_drive_sk_aa') or '').strip()
        if url and not (url.startswith('https://') or url.startswith('http://')):
            raise forms.ValidationError('Link Google Drive SK AA harus diawali dengan https://.')
        return url


class ItemPAKPrestasiForm(forms.ModelForm):
    class Meta:
        model = ItemPAKPrestasiAA
        fields = ['tahun', 'batasan_ak', 'ak_prestasi', 'keterangan']
        widgets = {
            'tahun': forms.TextInput(attrs={'class': 'form-control form-control-sm', 'placeholder': '2025'}),
            'batasan_ak': forms.NumberInput(attrs={'class': 'form-control form-control-sm', 'step': '0.01'}),
            'ak_prestasi': forms.NumberInput(attrs={'class': 'form-control form-control-sm js-ak-prestasi', 'step': '0.01'}),
            'keterangan': forms.TextInput(attrs={'class': 'form-control form-control-sm'}),
        }


class ItemKonversiKinerjaForm(forms.ModelForm):
    class Meta:
        model = ItemKonversiKinerjaAA
        fields = ['predikat', 'prosentase', 'koefisien', 'angka_kredit']
        widgets = {
            'predikat': forms.Select(attrs={'class': 'form-select form-select-sm js-predikat-select'}),
            'prosentase': forms.TextInput(attrs={'class': 'form-control form-control-sm js-prosentase'}),
            'koefisien': forms.NumberInput(attrs={'class': 'form-control form-control-sm', 'step': '0.01'}),
            'angka_kredit': forms.NumberInput(attrs={'class': 'form-control form-control-sm js-ak-konversi', 'step': '0.01'}),
        }


PAKPrestasiFormSet = inlineformset_factory(
    PengajuanJAD,
    ItemPAKPrestasiAA,
    form=ItemPAKPrestasiForm,
    extra=1,
    can_delete=True,
)

KonversiKinerjaFormSet = inlineformset_factory(
    PengajuanJAD,
    ItemKonversiKinerjaAA,
    form=ItemKonversiKinerjaForm,
    extra=1,
    can_delete=True,
)
