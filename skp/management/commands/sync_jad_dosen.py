import re
from datetime import date, datetime

import openpyxl
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q

from skp.models import Dosen

User = get_user_model()

MONTH_MAP = {
    'january': 1, 'januari': 1, 'janurari': 1, 'jan': 1,
    'february': 2, 'februari': 2, 'febriari': 2, 'feb': 2,
    'march': 3, 'maret': 3, 'mareti': 3, 'mar': 3,
    'april': 4, 'apr': 4,
    'may': 5, 'mei': 5,
    'june': 6, 'juni': 6, 'jun': 6,
    'july': 7, 'juli': 7, 'jul': 7,
    'august': 8, 'agustus': 8, 'aug': 8, 'ags': 8,
    'september': 9, 'sep': 9, 'sept': 9,
    'october': 10, 'oktober': 10, 'oct': 10, 'okt': 10,
    'november': 11, 'nov': 11,
    'december': 12, 'desember': 12, 'dec': 12, 'des': 12,
}

TIM_PENILAI_AA_NIDNS = {'0405119501', '0403048803', '0410087407'}
JABATAN_RANK = {
    'Tenaga Pengajar': 0,
    'Asisten Ahli': 1,
    'Lektor': 2,
    'Lektor Kepala': 3,
    'Profesor/Guru Besar': 4,
}


def _clean_code(value):
    if value is None:
        return ''
    text = str(value).replace('\xa0', '').replace('\t', '').replace('\n', '').strip()
    if text.endswith('.0') and text[:-2].isdigit():
        text = text[:-2]
    text = re.sub(r'\s+', '', text)
    if text in ('', '-', 'None'):
        return ''
    return text


def _clean_text(value):
    if value is None:
        return ''
    return re.sub(r'\s+', ' ', str(value).replace('\xa0', ' ')).strip()


def _parse_tmt_date(value):
    if value is None or value == '':
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value

    text = _clean_text(value)
    if not text or text == '-':
        return None

    # Perbaiki typo tahun 5 digit seperti '1 April 20008' -> '1 April 2008'
    text = re.sub(r'\b2000(\d)\b', r'200\1', text)

    match = re.match(r'^(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})$', text)
    if match:
        day = int(match.group(1))
        month_name = match.group(2).lower()
        year = int(match.group(3))
        month = MONTH_MAP.get(month_name)
        if month and 1950 <= year <= 2035:
            try:
                return date(year, month, day)
            except ValueError:
                return None

    for fmt in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y'):
        try:
            dt = datetime.strptime(text, fmt).date()
            if 1950 <= dt.year <= 2035:
                return dt
        except ValueError:
            continue
    return None


def _normalize_name_key(name):
    text = _clean_text(name).lower()
    # Ambil bagian sebelum koma pertama bila ada gelar di belakang
    text = text.split(',')[0]
    # Hapus gelar depan umum
    prefixes = (
        r'\bassoc\.?\s*prof\.?', r'\bprof\.?', r'\bdr\.?', r'\bdrs\.?',
        r'\bdra\.?', r'\bir\.?', r'\bh\.?', r'\bhh\.?', r'\beng\.?',
    )
    for pat in prefixes:
        text = re.sub(pat, ' ', text)
    text = re.sub(r'[^a-z\s]', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()


class Command(BaseCommand):
    help = 'Sinkronisasi data diri dosen, Jabatan Akademik, dan TMT Jabatan Akademik dari file Excel.'

    def add_arguments(self, parser):
        parser.add_argument('excel_path', type=str, help='Path lengkap file Excel Rekap Data Dosen.')

    def handle(self, *args, **options):
        excel_path = options['excel_path']
        wb = openpyxl.load_workbook(excel_path, data_only=True)
        ws = wb['Rekap Data Dosen']

        # Kumpulkan & deduplikasi baris Excel berdasarkan NIDN / NUPTK / nama normalisasi
        rows_by_key = {}
        raw_count = 0
        for row_idx in range(2, ws.max_row + 1):
            no_val = ws.cell(row_idx, 1).value
            nama = _clean_text(ws.cell(row_idx, 4).value)
            if not nama or no_val is None:
                continue
            raw_count += 1
            nidn_or_nip = _clean_code(ws.cell(row_idx, 2).value)
            nuptk = _clean_code(ws.cell(row_idx, 3).value)
            prodi = _clean_text(ws.cell(row_idx, 5).value)
            jabatan_raw = _clean_text(ws.cell(row_idx, 9).value)
            tmt_jad = _parse_tmt_date(ws.cell(row_idx, 10).value)

            jabatan = Dosen.normalisasi_jabatan(jabatan_raw) if jabatan_raw else 'Tenaga Pengajar'
            if not jabatan_raw:
                tmt_jad = None

            # Bedakan NIDN/NIP vs NUPTK jika kolom B berisi 16 digit NUPTK
            nidn = nidn_or_nip
            if nidn and nuptk and nidn == nuptk and len(nidn) == 16:
                nidn = ''

            dedup_key = nidn or nuptk or _normalize_name_key(nama)
            record = {
                'nidn': nidn,
                'nuptk': nuptk,
                'nama': nama,
                'prodi': prodi,
                'jabatan': jabatan,
                'tmt_jad': tmt_jad,
            }

            if dedup_key in rows_by_key:
                existing = rows_by_key[dedup_key]
                # Pertahankan jabatan tertinggi / baris yang punya TMT & NUPTK lebih lengkap
                if JABATAN_RANK.get(record['jabatan'], 0) > JABATAN_RANK.get(existing['jabatan'], 0):
                    existing['jabatan'] = record['jabatan']
                if record['tmt_jad'] and not existing['tmt_jad']:
                    existing['tmt_jad'] = record['tmt_jad']
                if record['nuptk'] and not existing['nuptk']:
                    existing['nuptk'] = record['nuptk']
                if len(record['nama']) > len(existing['nama']):
                    existing['nama'] = record['nama']
            else:
                rows_by_key[dedup_key] = record

        # Indeks dosen eksisting di DB agar pencocokan cepat & akurat
        existing_dosen = list(Dosen.objects.all())
        by_nidn = {d.nidn.strip(): d for d in existing_dosen if d.nidn}
        by_nuptk = {d.nuptk.strip(): d for d in existing_dosen if d.nuptk}
        by_nip = {d.nip.strip(): d for d in existing_dosen if d.nip}
        by_name = {}
        for d in existing_dosen:
            key = _normalize_name_key(d.nama_lengkap)
            if key and key not in by_name:
                by_name[key] = d

        updated = 0
        created = 0
        with transaction.atomic():
            for rec in rows_by_key.values():
                dosen = None
                if rec['nidn'] and rec['nidn'] in by_nidn:
                    dosen = by_nidn[rec['nidn']]
                elif rec['nuptk'] and rec['nuptk'] in by_nuptk:
                    dosen = by_nuptk[rec['nuptk']]
                elif rec['nidn'] and rec['nidn'] in by_nip:
                    dosen = by_nip[rec['nidn']]
                else:
                    name_key = _normalize_name_key(rec['nama'])
                    if name_key and name_key in by_name:
                        dosen = by_name[name_key]

                if dosen is not None:
                    changed = []
                    if dosen.jabatan_fungsional != rec['jabatan']:
                        dosen.jabatan_fungsional = rec['jabatan']
                        changed.append('jabatan_fungsional')
                    if dosen.tmt_jabatan_fungsional != rec['tmt_jad']:
                        dosen.tmt_jabatan_fungsional = rec['tmt_jad']
                        changed.append('tmt_jabatan_fungsional')
                    if rec['prodi'] and not dosen.homebase_prodi:
                        dosen.homebase_prodi = rec['prodi']
                        changed.append('homebase_prodi')
                    if rec['nuptk'] and not dosen.nuptk and rec['nuptk'] not in by_nuptk:
                        dosen.nuptk = rec['nuptk']
                        by_nuptk[rec['nuptk']] = dosen
                        changed.append('nuptk')
                    if rec['nidn'] and not dosen.nidn and rec['nidn'] not in by_nidn:
                        dosen.nidn = rec['nidn']
                        by_nidn[rec['nidn']] = dosen
                        changed.append('nidn')
                    if changed:
                        dosen.save(update_fields=changed + ['updated_at'])
                        updated += 1
                else:
                    nidn_val = rec['nidn'] if (rec['nidn'] and rec['nidn'] not in by_nidn) else None
                    nuptk_val = rec['nuptk'] if (rec['nuptk'] and rec['nuptk'] not in by_nuptk) else None
                    username = nidn_val or nuptk_val or re.sub(r'[^a-z0-9]+', '_', _normalize_name_key(rec['nama']))[:30]
                    base_username = username
                    suffix = 1
                    while User.objects.filter(username=username).exists():
                        username = f"{base_username[:25]}_{suffix}"
                        suffix += 1
                    user = User.objects.create_user(
                        username=username,
                        first_name=rec['nama'][:150],
                        password='NusaPutra@2026',
                    )
                    dosen = Dosen.objects.create(
                        nama_lengkap=rec['nama'],
                        nidn=nidn_val,
                        nuptk=nuptk_val,
                        homebase_prodi=rec['prodi'] or None,
                        jabatan_fungsional=rec['jabatan'],
                        tmt_jabatan_fungsional=rec['tmt_jad'],
                        user=user,
                        aktif=True,
                        wajib_ganti_password=True,
                    )
                    if nidn_val:
                        by_nidn[nidn_val] = dosen
                    if nuptk_val:
                        by_nuptk[nuptk_val] = dosen
                    by_name[_normalize_name_key(rec['nama'])] = dosen
                    created += 1

            # Dosen yang belum punya jabatan fungsional otomatis jadi 'Tenaga Pengajar' (TMT JAD kosong)
            normalized_empty = 0
            for d in Dosen.objects.all():
                norm = Dosen.normalisasi_jabatan(d.jabatan_fungsional)
                changed = []
                if not d.jabatan_fungsional or d.jabatan_fungsional.strip() in ('', '-'):
                    d.jabatan_fungsional = 'Tenaga Pengajar'
                    d.tmt_jabatan_fungsional = None
                    changed.extend(['jabatan_fungsional', 'tmt_jabatan_fungsional'])
                    normalized_empty += 1
                elif d.jabatan_fungsional != norm:
                    d.jabatan_fungsional = norm
                    changed.append('jabatan_fungsional')

                should_be_penilai = (d.nidn or '') in TIM_PENILAI_AA_NIDNS
                if should_be_penilai and not d.is_tim_penilai_aa:
                    d.is_tim_penilai_aa = True
                    changed.append('is_tim_penilai_aa')

                if changed:
                    d.save(update_fields=changed + ['updated_at'])

        # Ringkasan distribusi hasil sinkronisasi
        dist = {}
        for j in Dosen.JABATAN_URUTAN:
            dist[j] = Dosen.objects.filter(jabatan_fungsional=j).count()
        penilai_list = list(Dosen.objects.filter(is_tim_penilai_aa=True).values_list('nama_lengkap', 'nidn'))

        self.stdout.write(self.style.SUCCESS(
            f'Sinkronisasi selesai! Baris Excel: {raw_count} (unik: {len(rows_by_key)}) | '
            f'Diperbarui: {updated} | Ditambahkan: {created} | '
            f'Diubah ke Tenaga Pengajar (tanpa jabatan): {normalized_empty}'
        ))
        self.stdout.write(f'Total Dosen di DB lokal: {Dosen.objects.count()}')
        self.stdout.write(f'Distribusi Jabatan: {dist}')
        self.stdout.write(f'Tim Penilai AA (plus Admin): {penilai_list}')
