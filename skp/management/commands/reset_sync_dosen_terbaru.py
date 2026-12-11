import re
import unicodedata

import openpyxl
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from skp.models import (
    DEFAULT_DOSEN_PASSWORD,
    ArsipDokumenDosen,
    DokumenSKP,
    Dosen,
    KegiatanDosen,
    PeriodeSKP,
)

User = get_user_model()

PROTECTED_ADMIN_USERNAMES = {'admin', 'yuswan'}
PROTECTED_DOSEN_NIDNS = {
    '0403048803',  # Dr. Samsul Pahmi
    '0410087407',  # Dr. Kurniawan
    '0405119501',  # Dede Sukmawan
}

FRONT_TITLES = {'prof', 'prof.', 'dr', 'dr.', 'drs', 'drs.', 'dra', 'dra.', 'ir', 'ir.', 'h', 'h.', 'hj', 'hj.'}


def _clean_code(value):
    if value is None:
        return ''
    text = str(value).replace('\xa0', '').replace('\t', '').replace('\n', '').strip()
    if text.endswith('.0') and text[:-2].isdigit():
        text = text[:-2]
    text = re.sub(r'\s+', '', text)
    if text in ('', '-', 'None', 'none', 'null'):
        return ''
    return text


def _clean_text(value):
    if value is None:
        return ''
    return re.sub(r'\s+', ' ', str(value).replace('\xa0', ' ')).strip()


def _normalize_core_name(name):
    """Menormalisasi nama inti dosen (huruf kecil, tanpa gelar umum & tanda baca) untuk pencocokan TMT lama."""
    s = unicodedata.normalize('NFKD', _clean_text(name)).lower()
    # Buang gelar setelah koma bila ada
    s = s.split(',')[0]
    tokens = re.findall(r'[a-z]+', s)
    ignore = {
        'assoc', 'prof', 'dr', 'drs', 'dra', 'ir', 'h', 'hj', 'phd', 'ph', 'd',
        'st', 'mt', 'skom', 'mkom', 'spd', 'mpd', 'se', 'mm', 'sh', 'mh', 'ssi', 'msi',
        'mba', 'msc', 'meng', 'mak', 'sds', 'mds', 'ssn', 'msn', 'sked', 'mkes',
    }
    kept = [t for t in tokens if t not in ignore]
    return ' '.join(kept) if kept else ' '.join(tokens)


def _format_nama_dan_gelar(nama_raw, gelar_raw):
    """Menggabungkan Nama Dosen & Gelar dari Excel secara rapi tanpa duplikasi gelar."""
    nama = _clean_text(nama_raw)
    gelar = _clean_text(gelar_raw)
    if not gelar or gelar == '-':
        return nama
    # Jika nama sudah mengandung koma gelar (mis. BAMBNAG JATMIKA,S.ST,MT), rapikan spasi saja
    if ',' in nama:
        return re.sub(r'\s*,\s*', ', ', nama)

    parts = [p.strip() for p in gelar.split(',') if p.strip()]
    seen_lower = set()
    front = []
    back = []
    nama_lower = nama.lower()
    for p in parts:
        key = p.lower().rstrip('.')
        if key in seen_lower:
            continue
        seen_lower.add(key)
        if p.lower() in FRONT_TITLES:
            if p.lower() == 'dr.':
                lbl = 'Dr.'
            elif p.lower() == 'dr':
                lbl = 'Dr.'
            elif p.lower() in ('ir', 'ir.'):
                lbl = 'Ir.'
            elif p.lower() in ('drs', 'drs.'):
                lbl = 'Drs.'
            elif p.lower() in ('dra', 'dra.'):
                lbl = 'Dra.'
            else:
                lbl = p
            if lbl.lower().rstrip('.') not in re.findall(r'[a-z]+', nama_lower):
                front.append(lbl)
        else:
            if key not in nama_lower:
                back.append(p)

    prefix = (' '.join(front) + ' ') if front else ''
    suffix = (', ' + ', '.join(back)) if back else ''
    return f'{prefix}{nama}{suffix}'.strip()


class Command(BaseCommand):
    help = (
        'Menyalin data pelengkap (TMT JAD, dll.) yang cocok dari DB lama, '
        'menghapus data & akun dosen lama kecuali 5 akun yang dipertahankan '
        '(admin, Yuswan, Samsul Pahmi, Dr. Kurniawan, Dede Sukmawan), '
        'lalu mengimpor bersih 223 dosen terbaru (Dosen Tetap berakun + Dosen Tidak Tetap khusus Arsip).'
    )

    def add_arguments(self, parser):
        parser.add_argument('excel_path', type=str, help='Path file Excel daftar dosen terbaru')

    def handle(self, *args, **options):
        excel_path = options['excel_path']
        wb = openpyxl.load_workbook(excel_path, data_only=True)
        ws = wb.active

        rows = []
        seen_nidn = set()
        seen_nuptk = set()
        for r in range(2, ws.max_row + 1):
            nama_raw = _clean_text(ws.cell(r, 4).value)
            if not nama_raw:
                continue
            nidn = _clean_code(ws.cell(r, 2).value) or None
            nuptk = _clean_code(ws.cell(r, 3).value) or None
            if nidn and nidn in seen_nidn:
                nidn = None
            if nidn:
                seen_nidn.add(nidn)
            if nuptk and nuptk in seen_nuptk:
                nuptk = None
            if nuptk:
                seen_nuptk.add(nuptk)

            ikatan = Dosen.normalisasi_ikatan_kerja(ws.cell(r, 5).value)
            gelar_raw = _clean_text(ws.cell(r, 6).value)
            jabatan = Dosen.normalisasi_jabatan(ws.cell(r, 7).value)
            pendidikan = _clean_text(ws.cell(r, 8).value)
            prodi = _clean_text(ws.cell(r, 10).value)

            rows.append({
                'nidn': nidn,
                'nuptk': nuptk,
                'nama_raw': nama_raw,
                'gelar_raw': gelar_raw,
                'nama_lengkap': _format_nama_dan_gelar(nama_raw, gelar_raw),
                'core_name': _normalize_core_name(nama_raw),
                'ikatan': ikatan,
                'jabatan': jabatan,
                'pendidikan': pendidikan,
                'prodi': prodi,
            })

        with transaction.atomic():
            # 1. Snapshot data lama untuk menyalin TMT JAD & data pelengkap yang cocok
            old_by_nidn = {}
            old_by_nuptk = {}
            old_by_core = {}
            protected_dosen_by_nidn = {}
            protected_user_ids = set()

            for u in User.objects.all():
                if u.is_staff or u.is_superuser or u.username.lower() in PROTECTED_ADMIN_USERNAMES:
                    protected_user_ids.add(u.id)

            all_old_dosen = list(Dosen.objects.select_related('user').all())
            for d in all_old_dosen:
                snap = {
                    'id': d.id,
                    'nip': d.nip,
                    'email': d.email,
                    'kode_prodi': d.kode_prodi,
                    'pangkat_golongan': d.pangkat_golongan,
                    'tmt': d.tmt,
                    'tmt_terverifikasi': d.tmt_terverifikasi,
                    'tmt_jabatan_fungsional': d.tmt_jabatan_fungsional,
                    'tmt_pangkat_golongan': d.tmt_pangkat_golongan,
                    'jenis_kelamin': d.jenis_kelamin,
                    'tempat_lahir': d.tempat_lahir,
                    'tanggal_lahir': d.tanggal_lahir,
                    'tahun_lulus_tertinggi': d.tahun_lulus_tertinggi,
                    'bidang_ilmu': d.bidang_ilmu,
                    'fakultas': d.fakultas,
                    'foto_profil': d.foto_profil.name if d.foto_profil else '',
                }
                if d.nidn:
                    old_by_nidn[d.nidn] = snap
                    if d.nidn in PROTECTED_DOSEN_NIDNS:
                        protected_dosen_by_nidn[d.nidn] = d
                        if d.user_id:
                            protected_user_ids.add(d.user_id)
                if d.nuptk:
                    old_by_nuptk[d.nuptk] = snap
                core = _normalize_core_name(d.nama_lengkap)
                if core and core not in old_by_core:
                    old_by_core[core] = snap

            # Backup metadata ArsipDokumenDosen yang diunggah sebelumnya agar bisa di-relink bila dosennya ada di daftar baru
            saved_arsip_records = []
            for a in ArsipDokumenDosen.objects.select_related('dosen').all():
                if a.dosen.nidn in PROTECTED_DOSEN_NIDNS:
                    continue
                saved_arsip_records.append({
                    'old_nidn': a.dosen.nidn,
                    'old_nuptk': a.dosen.nuptk,
                    'old_core': _normalize_core_name(a.dosen.nama_lengkap),
                    'kategori': a.kategori,
                    'judul': a.judul,
                    'nomor_dokumen': a.nomor_dokumen,
                    'tahun': a.tahun,
                    'file_name': a.file_dokumen.name if a.file_dokumen else '',
                    'nama_file': a.nama_file,
                    'diunggah_oleh_id': a.diunggah_oleh_id if a.diunggah_oleh_id in protected_user_ids else None,
                })

            # 2. Hapus seluruh data dosen lama & akun user lama KECUALI 5 akun yang dipertahankan
            protected_dosen_ids = {d.id for d in protected_dosen_by_nidn.values()}
            DokumenSKP.objects.exclude(dosen_id__in=protected_dosen_ids).delete()
            KegiatanDosen.objects.exclude(dosen_id__in=protected_dosen_ids).delete()
            PeriodeSKP.objects.exclude(dosen_id__in=protected_dosen_ids).delete()
            deleted_dosen_count, _ = Dosen.objects.exclude(pk__in=protected_dosen_ids).delete()
            deleted_users_count, _ = User.objects.exclude(pk__in=protected_user_ids).delete()

            # 3. Proses 223 dosen terbaru
            used_nips = {d.nip for d in protected_dosen_by_nidn.values() if d.nip}
            used_usernames = set(User.objects.values_list('username', flat=True))

            updated_protected = 0
            created_tetap = 0
            created_tidak_tetap = 0
            tmt_copied = 0
            new_dosen_lookup = []

            for item in rows:
                nidn = item['nidn']
                nuptk = item['nuptk']
                snap = (
                    (old_by_nidn.get(nidn) if nidn else None)
                    or (old_by_nuptk.get(nuptk) if nuptk else None)
                    or old_by_core.get(item['core_name'])
                )

                # A. 3 Dosen Tim Penilai AA yang dipertahankan utuh (akun & password TIDAK disentuh)
                if nidn and nidn in protected_dosen_by_nidn:
                    d = protected_dosen_by_nidn[nidn]
                    d.nuptk = nuptk or d.nuptk
                    d.jabatan_fungsional = item['jabatan']
                    d.status_dosen_tetap = 'Dosen Tetap'
                    d.homebase_prodi = item['prodi'] or d.homebase_prodi
                    d.pendidikan_tertinggi = item['pendidikan'] or d.pendidikan_tertinggi
                    d.is_tim_penilai_aa = True
                    d.aktif = True
                    d.save()
                    if d.tmt_jabatan_fungsional:
                        tmt_copied += 1
                    updated_protected += 1
                    new_dosen_lookup.append((d, item['core_name']))
                    continue

                # B. Siapkan data pelengkap yang disalin dari data lama (TMT JAD, pangkat, dll.)
                copied_nip = None
                if snap and snap.get('nip') and snap['nip'] not in used_nips:
                    copied_nip = snap['nip']
                    used_nips.add(copied_nip)

                tmt_jad = snap['tmt_jabatan_fungsional'] if snap else None
                if tmt_jad:
                    tmt_copied += 1

                # C. Buat akun login HANYA untuk Dosen Tetap
                user_obj = None
                wajib_ganti = False
                if item['ikatan'] == 'Dosen Tetap':
                    base_uname = nidn or nuptk or copied_nip or re.sub(r'[^a-z0-9]+', '_', item['core_name'])[:30]
                    uname = base_uname
                    suffix_idx = 2
                    while uname in used_usernames:
                        uname = f'{base_uname}_{suffix_idx}'
                        suffix_idx += 1
                    used_usernames.add(uname)

                    user_obj = User(
                        username=uname,
                        first_name=item['nama_lengkap'][:150],
                        email=(snap.get('email') or '') if snap else '',
                        is_active=True,
                        is_staff=False,
                        is_superuser=False,
                    )
                    user_obj.set_password(DEFAULT_DOSEN_PASSWORD)
                    user_obj.save()
                    wajib_ganti = True
                    created_tetap += 1
                else:
                    created_tidak_tetap += 1

                d_new = Dosen.objects.create(
                    nama_lengkap=item['nama_lengkap'],
                    nip=copied_nip,
                    nidn=nidn,
                    nuptk=nuptk,
                    email=(snap.get('email') or None) if snap else None,
                    kode_prodi=(snap.get('kode_prodi') or None) if snap else None,
                    homebase_prodi=item['prodi'],
                    pangkat_golongan=(snap.get('pangkat_golongan') or None) if snap else None,
                    jabatan_fungsional=item['jabatan'],
                    tmt=(snap.get('tmt') or None) if snap else None,
                    tmt_terverifikasi=bool(snap.get('tmt_terverifikasi')) if snap else False,
                    tmt_jabatan_fungsional=tmt_jad,
                    tmt_pangkat_golongan=(snap.get('tmt_pangkat_golongan') or None) if snap else None,
                    status_dosen_tetap=item['ikatan'],
                    jenis_kelamin=(snap.get('jenis_kelamin') or '') if snap else '',
                    tempat_lahir=(snap.get('tempat_lahir') or '') if snap else '',
                    tanggal_lahir=(snap.get('tanggal_lahir') or None) if snap else None,
                    pendidikan_tertinggi=item['pendidikan'],
                    tahun_lulus_tertinggi=(snap.get('tahun_lulus_tertinggi') or '') if snap else '',
                    bidang_ilmu=(snap.get('bidang_ilmu') or '') if snap else '',
                    fakultas=(snap.get('fakultas') or '') if snap else '',
                    foto_profil=(snap.get('foto_profil') or None) if snap else None,
                    is_tim_penilai_aa=(nidn in PROTECTED_DOSEN_NIDNS),
                    aktif=True,
                    wajib_ganti_password=wajib_ganti,
                    user=user_obj,
                )
                new_dosen_lookup.append((d_new, item['core_name']))

            # 4. Re-link ArsipDokumenDosen yang tadi sempat diunggah bila dosennya ada di daftar 223 terbaru
            relinked_arsip = 0
            new_by_nidn = {d.nidn: d for d, _ in new_dosen_lookup if d.nidn}
            new_by_nuptk = {d.nuptk: d for d, _ in new_dosen_lookup if d.nuptk}
            new_by_core = {c: d for d, c in new_dosen_lookup if c}
            for rec in saved_arsip_records:
                target = (
                    (new_by_nidn.get(rec['old_nidn']) if rec['old_nidn'] else None)
                    or (new_by_nuptk.get(rec['old_nuptk']) if rec['old_nuptk'] else None)
                    or new_by_core.get(rec['old_core'])
                )
                if target and rec['file_name']:
                    ArsipDokumenDosen.objects.create(
                        dosen=target,
                        kategori=rec['kategori'],
                        judul=rec['judul'],
                        nomor_dokumen=rec['nomor_dokumen'],
                        tahun=rec['tahun'],
                        file_dokumen=rec['file_name'],
                        nama_file=rec['nama_file'],
                        diunggah_oleh_id=rec['diunggah_oleh_id'],
                    )
                    relinked_arsip += 1

        total_dosen = Dosen.objects.count()
        total_tetap = Dosen.objects.filter(aktif=True, status_dosen_tetap='Dosen Tetap').count()
        total_tidak_tetap = Dosen.objects.filter(aktif=True, status_dosen_tetap='Dosen Tidak Tetap').count()
        total_users = User.objects.count()
        dist = {
            j: Dosen.objects.filter(aktif=True, status_dosen_tetap='Dosen Tetap', jabatan_fungsional=j).count()
            for j in Dosen.JABATAN_URUTAN
        }
        self.stdout.write(self.style.SUCCESS(
            f'Sinkronisasi selesai! Baris Excel: {len(rows)} | '
            f'Dipertahankan (3 Tim Penilai): {updated_protected} | '
            f'Dosen Tetap Baru (berakun): {created_tetap} | '
            f'Dosen Tidak Tetap Baru (khusus Arsip, tanpa akun): {created_tidak_tetap} | '
            f'TMT JAD disalin: {tmt_copied} | Arsip direlink: {relinked_arsip}'
        ))
        self.stdout.write(
            f'Dihapus sementara: {deleted_dosen_count} objek terkait dosen lama, {deleted_users_count} akun user lama.'
        )
        self.stdout.write(
            f'Total Akhir DB -> Dosen: {total_dosen} (Tetap Aktif: {total_tetap}, Tidak Tetap Aktif: {total_tidak_tetap}) | Total User: {total_users}'
        )
        self.stdout.write(f'Distribusi Jabatan Dosen Tetap Aktif: {dist}')
