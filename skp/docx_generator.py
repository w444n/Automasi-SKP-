from io import BytesIO
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

TEMPLATE_PATH = (
    Path(__file__).resolve().parent
    / 'templates'
    / 'skp'
    / 'dokumen'
    / 'SKP_Template.docx'
)

BULAN_INDONESIA = {
    1: 'Januari',
    2: 'Februari',
    3: 'Maret',
    4: 'April',
    5: 'Mei',
    6: 'Juni',
    7: 'Juli',
    8: 'Agustus',
    9: 'September',
    10: 'Oktober',
    11: 'November',
    12: 'Desember',
}

HEADER_KATEGORI_TEMPLATE = {
    'PENGAJARAN': (
        'Meningkatnya kualitas dan mutu pembelajaran yang sesuai dengan '
        'rencana strategis perguruan tinggi (Penugasan dari Rektor).'
    ),
    'PENELITIAN': (
        'Meningkatnya jumlah dan kualitas penelitian dosen '
        '(Penugasan dari Rektor).'
    ),
    'PENGABDIAN': (
        'Meningkatnya kualitas kegiatan pengabdian kepada masyarakat '
        '(Penugasan dari Rektor).'
    ),
    'PENUNJANG': (
        'Meningkatnya kualitas dosen melalui unsur penunjang '
        '(Penugasan dari Yayasan dan Wakil Rektor).'
    ),
}


def format_tanggal_indonesia(tanggal):
    """Memformat objek tanggal ke format DD Bulan YYYY berbahasa Indonesia."""
    if not tanggal:
        return '-'
    return f'{tanggal.day:02d} {BULAN_INDONESIA[tanggal.month]} {tanggal.year}'


def _identitas_nomor(obj):
    """Mengembalikan label dan nomor identitas (NIDN/NUPTK/NIP) yang tersedia."""
    if getattr(obj, 'nidn', None):
        return 'NIDN', obj.nidn
    if getattr(obj, 'nuptk', None):
        return 'NUPTK', obj.nuptk
    if getattr(obj, 'nip', None):
        return 'NIP', obj.nip
    return 'NIDN', '-'


def _set_cell_text(cell, text, default_size_pt=9.0, alignment=None):
    """Mengisi sel satu paragraf dengan mempertahankan font Times New Roman."""
    font_name = 'Times New Roman'
    font_size = Pt(default_size_pt)
    orig_alignment = alignment

    if cell.paragraphs:
        first_para = cell.paragraphs[0]
        if orig_alignment is None:
            orig_alignment = first_para.alignment
        for run in first_para.runs:
            if run.font.name:
                font_name = run.font.name
            if run.font.size:
                font_size = run.font.size
            break

    cell.text = str(text or '')
    for para in cell.paragraphs:
        if orig_alignment is not None:
            para.alignment = orig_alignment
        for run in para.runs:
            run.font.name = font_name
            run.font.size = font_size


def _set_cell_paragraphs(cell, paragraphs_spec, font_size_pt=9.0):
    """
    Menulis daftar paragraf terstruktur ke dalam sel Word dengan rapi,
    rata kanan-kiri (justify), dan jarak antarparagraf yang proporsional.
    """
    # Kosongkan isi sel dengan aman sambil menyisakan satu paragraf awal.
    cell.text = ''
    for idx, spec in enumerate(paragraphs_spec):
        if isinstance(spec, str):
            text = spec
            bold = False
            align = WD_ALIGN_PARAGRAPH.JUSTIFY
            space_after = 3
        else:
            text = spec.get('text', '')
            bold = spec.get('bold', False)
            align = spec.get('align', WD_ALIGN_PARAGRAPH.JUSTIFY)
            space_after = spec.get('space_after', 3)

        para = cell.paragraphs[0] if idx == 0 else cell.add_paragraph()
        para.alignment = align
        pf = para.paragraph_format
        pf.space_before = Pt(0)
        pf.space_after = Pt(space_after)
        pf.line_spacing = 1.15

        run = para.add_run(text)
        run.font.name = 'Times New Roman'
        run.font.size = Pt(font_size_pt)
        if bold:
            run.bold = True


def _justify_existing_cell(cell, default_size_pt=8.0):
    """Merapikan perataan sel bawaan template menjadi justify tanpa mengubah isinya."""
    for para in cell.paragraphs:
        if para.text.strip():
            para.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            pf = para.paragraph_format
            pf.space_before = Pt(0)
            pf.space_after = Pt(3)
            pf.line_spacing = 1.15
            for run in para.runs:
                if not run.font.name:
                    run.font.name = 'Times New Roman'
                if not run.font.size:
                    run.font.size = Pt(default_size_pt)


def _replace_paragraph_text(paragraph, replacements):
    """Mengganti teks paragraf secara utuh sambil menjaga font Times New Roman."""
    original = paragraph.text
    updated = original
    for old, new in replacements:
        if old in updated:
            updated = updated.replace(old, new)

    if updated == original:
        return

    font_name = 'Times New Roman'
    font_size = None
    bold = None
    for run in paragraph.runs:
        if run.font.name:
            font_name = run.font.name
        if run.font.size:
            font_size = run.font.size
        if run.bold is not None:
            bold = run.bold
        break

    paragraph.text = updated
    for run in paragraph.runs:
        run.font.name = font_name
        if font_size is not None:
            run.font.size = font_size
        if bold is not None:
            run.bold = bold


def _build_hasil_kerja_paragraphs(kode_kategori, kategori_label, items):
    """
    Menyusun paragraf hasil kerja mengikuti gaya template Firman Mutaqin:
    judul sasaran strategis, sub-judul indikator, lalu uraian kegiatan rata kiri-kanan.
    """
    specs = [
        {
            'text': HEADER_KATEGORI_TEMPLATE[kode_kategori],
            'bold': False,
            'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
            'space_after': 3,
        },
        {
            'text': 'Ukuran keberhasilan / Indikator Kinerja Individu, dan Target:',
            'bold': False,
            'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
            'space_after': 4,
        },
    ]

    if not items:
        specs.append({
            'text': f'Belum ada kegiatan {kategori_label.lower()} yang diinput.',
            'bold': False,
            'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
            'space_after': 2,
        })
        return specs

    multi = len(items) > 1
    for idx, item in enumerate(items, start=1):
        prefix = f'{idx}. ' if multi else ''
        judul = (item.judul_kegiatan or '').strip()
        uraian = (item.uraian_kegiatan or '').strip()

        if kode_kategori == 'PENGAJARAN' and (
            getattr(item, 'periode_genap', '')
            or getattr(item, 'uraian_genap', '')
            or getattr(item, 'periode_ganjil', '')
            or getattr(item, 'uraian_ganjil', '')
        ):
            genap = (item.periode_genap or '').strip()
            u_genap = (item.uraian_genap or '').strip()
            ganjil = (item.periode_ganjil or '').strip()
            u_ganjil = (item.uraian_ganjil or '').strip()

            if genap or u_genap:
                teks_genap = f'{prefix}Periode Genap: {genap}' if genap else f'{prefix}Periode Genap'
                if u_genap:
                    teks_genap += f' — {u_genap}'
                specs.append({
                    'text': teks_genap,
                    'bold': False,
                    'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
                    'space_after': 2,
                })
            if ganjil or u_ganjil:
                ganjil_prefix = '' if (genap or u_genap) else prefix
                teks_ganjil = f'{ganjil_prefix}Periode Ganjil: {ganjil}' if ganjil else f'{ganjil_prefix}Periode Ganjil'
                if u_ganjil:
                    teks_ganjil += f' — {u_ganjil}'
                specs.append({
                    'text': teks_ganjil,
                    'bold': False,
                    'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
                    'space_after': 2,
                })

        elif kode_kategori == 'PENELITIAN' and (
            getattr(item, 'judul_jurnal', '') or getattr(item, 'indeks_jurnal', '')
        ):
            specs.append({
                'text': f'{prefix}{judul}',
                'bold': False,
                'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
                'space_after': 2,
            })
            if item.judul_jurnal:
                specs.append({
                    'text': f'Judul Jurnal/Artikel: {item.judul_jurnal.strip()}',
                    'bold': False,
                    'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
                    'space_after': 2,
                })
            if item.indeks_jurnal:
                specs.append({
                    'text': f'Index / Akreditasi Jurnal: {item.indeks_jurnal.strip()}',
                    'bold': False,
                    'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
                    'space_after': 2,
                })

        elif kode_kategori == 'PENGABDIAN':
            kalimat_utama = f'{prefix}{judul} — {uraian}' if uraian else f'{prefix}{judul}'
            specs.append({
                'text': kalimat_utama,
                'bold': False,
                'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
                'space_after': 2,
            })
            if getattr(item, 'kategori_pelaksanaan', ''):
                specs.append({
                    'text': f'Kategori: {item.kategori_pelaksanaan.strip()}',
                    'bold': False,
                    'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
                    'space_after': 2,
                })
            if getattr(item, 'tahun_kegiatan', ''):
                specs.append({
                    'text': f'Tahun Kegiatan: {item.tahun_kegiatan.strip()}',
                    'bold': False,
                    'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
                    'space_after': 2,
                })

        elif kode_kategori == 'PENUNJANG' and getattr(item, 'profesi_peran', ''):
            specs.append({
                'text': f'{prefix}{judul}',
                'bold': False,
                'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
                'space_after': 2,
            })
            specs.append({
                'text': f'Profesi/Peran: {item.profesi_peran.strip()}',
                'bold': False,
                'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
                'space_after': 2,
            })

        else:
            kalimat_utama = f'{prefix}{judul} — {uraian}' if uraian else f'{prefix}{judul}'
            specs.append({
                'text': kalimat_utama,
                'bold': False,
                'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
                'space_after': 2,
            })

        if item.indikator_target:
            specs.append({
                'text': f'Target: {item.indikator_target.strip()}',
                'bold': False,
                'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
                'space_after': 2,
            })

        if idx < len(items):
            specs[-1]['space_after'] = 4

    return specs


def _build_realisasi_paragraphs(items):
    """Menyusun paragraf realisasi dan bukti dukung yang rapi dan rata kiri-kanan."""
    if not items:
        return [{
            'text': '-',
            'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
            'space_after': 2,
        }]

    specs = []
    multi = len(items) > 1
    for idx, item in enumerate(items, start=1):
        prefix = f'{idx}. ' if multi else ''
        realisasi_txt = (item.realisasi or '').strip()
        judul_txt = (item.judul_kegiatan or '').strip()

        if realisasi_txt:
            teks_realisasi = f'{prefix}{judul_txt}: {realisasi_txt}' if multi else realisasi_txt
            specs.append({
                'text': teks_realisasi,
                'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
                'space_after': 2,
            })
        elif item.kategori == 'PENGAJARAN' and (
            getattr(item, 'periode_genap', '')
            or getattr(item, 'uraian_genap', '')
            or getattr(item, 'periode_ganjil', '')
            or getattr(item, 'uraian_ganjil', '')
        ):
            genap = (item.periode_genap or '').strip()
            ganjil = (item.periode_ganjil or '').strip()
            bagian = []
            if genap or item.uraian_genap:
                bagian.append(f'Periode Genap ({genap or "-"})')
            if ganjil or item.uraian_ganjil:
                bagian.append(f'Periode Ganjil ({ganjil or "-"})')
            specs.append({
                'text': f'{prefix}Perkuliahan {" & ".join(bagian)} telah dilaksanakan.',
                'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
                'space_after': 2,
            })
        elif item.kategori == 'PENELITIAN' and getattr(item, 'judul_jurnal', ''):
            indeks = f' ({item.indeks_jurnal.strip()})' if getattr(item, 'indeks_jurnal', '') else ''
            specs.append({
                'text': f'{prefix}{judul_txt}: {item.judul_jurnal.strip()}{indeks}.',
                'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
                'space_after': 2,
            })
        elif item.kategori == 'PENGABDIAN':
            tahun = f' (Tahun {item.tahun_kegiatan.strip()})' if getattr(item, 'tahun_kegiatan', '') else ''
            specs.append({
                'text': f'{prefix}{judul_txt}{tahun}: Telah dilaksanakan.',
                'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
                'space_after': 2,
            })
        elif item.kategori == 'PENUNJANG':
            peran = f' ({item.profesi_peran.strip()})' if getattr(item, 'profesi_peran', '') else ''
            specs.append({
                'text': f'{prefix}{judul_txt}{peran}: Telah dilaksanakan.',
                'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
                'space_after': 2,
            })
        else:
            specs.append({
                'text': f'{prefix}{judul_txt}: Telah dilaksanakan sesuai data yang diinput.',
                'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
                'space_after': 2,
            })

        bukti_parts = []
        if item.kategori == 'PENELITIAN' and getattr(item, 'tautan_bukti', ''):
            bukti_parts.append(f'Tautan: {item.tautan_bukti.strip()}')
        elif item.kategori == 'PENGABDIAN' and getattr(item, 'nomor_sk', ''):
            bukti_parts.append(f'Nomor SK Penugasan: {item.nomor_sk.strip()}')
        elif item.kategori == 'PENUNJANG' and getattr(item, 'nomor_sk', ''):
            bukti_parts.append(f'Nomor SK Penugasan/Keanggotaan: {item.nomor_sk.strip()}')
        elif item.bukti_dukung:
            bukti_parts.append(item.bukti_dukung.strip())

        if getattr(item, 'file_bukti_dukung', None) and item.file_bukti_dukung:
            bukti_parts.append(f'Lampiran: {Path(item.file_bukti_dukung.name).name}')
        if item.tanggal_kegiatan:
            bukti_parts.append(f'Tanggal: {format_tanggal_indonesia(item.tanggal_kegiatan)}')

        if bukti_parts:
            specs.append({
                'text': 'Bukti dukung: ' + ' | '.join(bukti_parts),
                'align': WD_ALIGN_PARAGRAPH.JUSTIFY,
                'space_after': 4 if idx < len(items) else 2,
            })
        elif idx < len(items):
            specs[-1]['space_after'] = 4

    return specs


def generate_skp_docx(dosen, periode, kegiatan_list, pejabat_penilai):
    """
    Mengisi template Word SKP asli (7 halaman) mengikuti format Firman Mutaqin:
    hanya mengganti identitas dosen, pejabat penilai, periode, tanggal, serta
    hasil kerja dan realisasi yang diinput, dengan perataan justify yang rapi.
    """
    if pejabat_penilai is None:
        raise ValueError(
            'Pejabat penilai SKP yang aktif belum diatur oleh administrator.'
        )

    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(
            f'Template Word SKP tidak ditemukan di: {TEMPLATE_PATH}'
        )

    doc = Document(str(TEMPLATE_PATH))

    dosen_id_label, dosen_id_val = _identitas_nomor(dosen)
    pejabat_id_label, pejabat_id_val = _identitas_nomor(pejabat_penilai)

    identitas_dosen = [
        ('Nama', dosen.nama_lengkap),
        ('NIDN', dosen_id_val),
        ('Pangkat / Gol.', dosen.pangkat_golongan or '-'),
        ('Jabatan', dosen.jabatan_fungsional or '-'),
        ('Unit Kerja', dosen.homebase_prodi or dosen.kode_prodi or '-'),
    ]

    identitas_penilai = {
        'Nama': pejabat_penilai.nama_lengkap,
        'NIDN': pejabat_id_val,
        'Pangkat / Gol.': pejabat_penilai.pangkat_golongan or '-',
        'Jabatan': pejabat_penilai.jabatan or '-',
        'Unit Kerja': pejabat_penilai.unit_kerja or '-',
    }

    # 1. Isi Tabel Identitas Pegawai & Pejabat Penilai (Tabel 0 dan Tabel 5).
    for table_idx in (0, 5):
        if table_idx < len(doc.tables):
            table = doc.tables[table_idx]
            for row_idx, (label, nilai_dosen) in enumerate(identitas_dosen, start=1):
                if row_idx < len(table.rows):
                    _set_cell_text(table.cell(row_idx, 2), nilai_dosen, default_size_pt=9.0)
                    _set_cell_text(
                        table.cell(row_idx, 5),
                        identitas_penilai[label],
                        default_size_pt=9.0,
                    )

    # 2. Isi Identitas pada Tabel Evaluasi (Tabel 4); pertahankan baris evaluasi/predikat template.
    if len(doc.tables) > 4:
        table_eval = doc.tables[4]
        for row_idx, (_, nilai_dosen) in enumerate(identitas_dosen, start=1):
            if row_idx < len(table_eval.rows):
                _set_cell_text(table_eval.cell(row_idx, 3), nilai_dosen, default_size_pt=9.0)

        penilai_order = ['Nama', 'NIDN', 'Pangkat / Gol.', 'Jabatan', 'Unit Kerja']
        for row_idx, key in enumerate(penilai_order, start=7):
            if row_idx < len(table_eval.rows):
                _set_cell_text(
                    table_eval.cell(row_idx, 3),
                    identitas_penilai[key],
                    default_size_pt=9.0,
                )

    # Kelompokkan kegiatan berdasarkan 4 kategori SKP.
    grouped = {
        'PENGAJARAN': [],
        'PENELITIAN': [],
        'PENGABDIAN': [],
        'PENUNJANG': [],
    }
    for item in kegiatan_list:
        if item.kategori in grouped:
            grouped[item.kategori].append(item)

    # 3. Isi Tabel Rencana Hasil Kerja (Tabel 1) dengan format rapi & justify (9.0 pt).
    #    R0=HASIL KERJA, R1=A. Utama, R2=Pengajaran, R3=Penelitian,
    #    R4=Pengabdian, R5=B. Tambahan, R6=Penunjang.
    if len(doc.tables) > 1:
        table_rencana = doc.tables[1]
        rencana_mapping = [
            (2, 'PENGAJARAN', 'Pengajaran'),
            (3, 'PENELITIAN', 'Penelitian'),
            (4, 'PENGABDIAN', 'Pengabdian'),
            (6, 'PENUNJANG', 'Penunjang'),
        ]
        for row_idx, kode, label in rencana_mapping:
            if row_idx < len(table_rencana.rows):
                _set_cell_paragraphs(
                    table_rencana.rows[row_idx].cells[1],
                    _build_hasil_kerja_paragraphs(kode, label, grouped[kode]),
                    font_size_pt=9.0,
                )

    # 4. Isi Tabel Realisasi Hasil Kerja (Tabel 7 & Tabel 8) dengan format rapi & justify (8.0 pt).
    #    Kolom Umpan Balik Berkelanjutan (C3) dipertahankan sesuai template Firman Mutaqin.
    if len(doc.tables) > 7 and len(doc.tables[7].rows) > 0:
        row_pengajaran = doc.tables[7].rows[0]
        _set_cell_paragraphs(
            row_pengajaran.cells[1],
            _build_hasil_kerja_paragraphs('PENGAJARAN', 'Pengajaran', grouped['PENGAJARAN']),
            font_size_pt=8.0,
        )
        _set_cell_paragraphs(
            row_pengajaran.cells[2],
            _build_realisasi_paragraphs(grouped['PENGAJARAN']),
            font_size_pt=8.0,
        )
        _justify_existing_cell(row_pengajaran.cells[3], default_size_pt=8.0)

    if len(doc.tables) > 8:
        table_realisasi = doc.tables[8]
        realisasi_mapping = [
            (0, 'PENELITIAN', 'Penelitian'),
            (1, 'PENGABDIAN', 'Pengabdian'),
            (3, 'PENUNJANG', 'Penunjang'),
        ]
        for row_idx, kode, label in realisasi_mapping:
            if row_idx < len(table_realisasi.rows):
                row = table_realisasi.rows[row_idx]
                _set_cell_paragraphs(
                    row.cells[1],
                    _build_hasil_kerja_paragraphs(kode, label, grouped[kode]),
                    font_size_pt=8.0,
                )
                _set_cell_paragraphs(
                    row.cells[2],
                    _build_realisasi_paragraphs(grouped[kode]),
                    font_size_pt=8.0,
                )
                _justify_existing_cell(row.cells[3], default_size_pt=8.0)

    # 5. Rapikan perataan justify pada kolom umpan balik perilaku kerja (Tabel 9 & 10)
    #    tanpa mengubah teks asli template.
    for table_idx in (9, 10):
        if table_idx < len(doc.tables):
            tbl = doc.tables[table_idx]
            start_row = 1 if table_idx == 9 else 0
            for row in tbl.rows[start_row:]:
                if len(row.cells) > 3:
                    _justify_existing_cell(row.cells[3], default_size_pt=9.0)

    # 6. Perbarui paragraf periode, tanggal, dan tanda tangan sesuai data aktual.
    tgl_mulai_id = format_tanggal_indonesia(periode.tanggal_mulai)
    tgl_selesai_id = format_tanggal_indonesia(periode.tanggal_selesai)
    periode_text = f'Periode: {tgl_mulai_id} s/d {tgl_selesai_id}'

    replacements = [
        ('Periode: 01 November 2024 s/d 31 Desember 2024', periode_text),
        ('Sukabumi, 01 November  2024', f'Sukabumi, {tgl_mulai_id}'),
        ('Sukabumi, 01 November 2024', f'Sukabumi, {tgl_mulai_id}'),
        ('Sukabumi, 02 Januari 2025', f'Sukabumi, {tgl_selesai_id}'),
        ('Firman Mutaqin, S.Ds,M.Ds', dosen.nama_lengkap),
        ('NIDN: 0405029503', f'{dosen_id_label}: {dosen_id_val}'),
        ('Dr. Kurniawan, S.T.,M.Si.,M.M.', pejabat_penilai.nama_lengkap),
        ('NIDN: 0410087407', f'{pejabat_id_label}: {pejabat_id_val}'),
        ('NIDN.0410087407', f'{pejabat_id_label}.{pejabat_id_val}'),
    ]

    for paragraph in doc.paragraphs:
        _replace_paragraph_text(paragraph, replacements)

    output = BytesIO()
    doc.save(output)
    output.seek(0)
    return output
