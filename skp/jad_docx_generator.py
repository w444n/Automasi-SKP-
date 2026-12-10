import io
import re
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

TEMPLATE_DIR = Path(__file__).resolve().parent / 'template_docs'
LETTERHEAD_DOCX = TEMPLATE_DIR / 'npu_letterhead.docx'
CREST_TOP_PNG = TEMPLATE_DIR / 'npu_crest_top.png'

HARI_ID = [
    'Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu', 'Minggu'
]
BULAN_ID = [
    '', 'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni',
    'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember',
]
ROMAWI_BULAN = [
    '', 'I', 'II', 'III', 'IV', 'V', 'VI',
    'VII', 'VIII', 'IX', 'X', 'XI', 'XII',
]
TERBILANG_TANGGAL = {
    1: 'Satu', 2: 'Dua', 3: 'Tiga', 4: 'Empat', 5: 'Lima',
    6: 'Enam', 7: 'Tujuh', 8: 'Delapan', 9: 'Sembilan', 10: 'Sepuluh',
    11: 'Sebelas', 12: 'Dua Belas', 13: 'Tiga Belas', 14: 'Empat Belas',
    15: 'Lima Belas', 16: 'Enam Belas', 17: 'Tujuh Belas', 18: 'Delapan Belas',
    19: 'Sembilan Belas', 20: 'Dua Puluh', 21: 'Dua Puluh Satu',
    22: 'Dua Puluh Dua', 23: 'Dua Puluh Tiga', 24: 'Dua Puluh Empat',
    25: 'Dua Puluh Lima', 26: 'Dua Puluh Enam', 27: 'Dua Puluh Tujuh',
    28: 'Dua Puluh Delapan', 29: 'Dua Puluh Sembilan', 30: 'Tiga Puluh',
    31: 'Tiga Puluh Satu',
}

# Default tetap sesuai template resmi Universitas Nusa Putra yang diberikan
KOMITE_MEMBERS_DEFAULT = [
    ('Muhamad Muslih, S.T., M.Kom', 'Ketua TIM Komite'),
    ('Dr. Nunik Destria Arianti, S.T., M.Kom', 'Sekretaris'),
    ('Dr. Samsul Pahmi, M.Pd', 'Anggota'),
    ('Anggy Pradiftha Junfirthana, S.Pd., M.T', 'Anggota'),
    ('CSA Teddy Lesmana, M.H', 'Anggota'),
    ('Falentino Sembiring, M.Kom', 'Anggota'),
    ('Prof. Deden Witarsyah, S.T., M.Eng., Ph. D.', 'Anggota'),
    ('Prof. Dr. Ir. Teddy Mantoro, M.Sc', 'Anggota'),
    ('Dr. Yusuf Iskandar, M.M', 'Anggota'),
    ('Dede Sukmawan, M.Kom', 'Anggota'),
]
KETUA_KOMITE_TTD = 'Muhamad Muslih, M.Kom'
KETUA_KOMITE_NUPTK = '8761764665130222'
TEMPAT_RAPAT_KOMITE = 'Ruang Meeting Gedung B lantai 6 Universitas Nusa Putra'

SENAT_MEMBERS_DEFAULT = [
    ('Prof. Dr. Ir. H. Koesmawan, M.Sc.,MBA,DBA', 'Ketua Senat'),
    ('Rida Ista Sitepu, SH., MH', 'Sekretaris Senat'),
    ('Dr. Nunik Destria Arianti, ST., M.Kom', 'Anggota'),
    ('Dr. Samsul Pahmi, M.Pd', 'Anggota'),
    ('Anggy Pradiftha Junfirthana, S.Pd., MT', 'Anggota'),
    ('Muhamad Muslih, ST., MT', 'Anggota'),
    ('Dr. Dyah Lyesmaya, S.S., M.Pd', 'Anggota'),
    ('Falentino Sembiring, M.Kom', 'Anggota'),
    ('Prof. Dr. Ir. Teddy Mantoro, M.Sc', 'Anggota'),
    ('Prof. Deden Witarsyah, S.T., M.Eng., Ph. D.', 'Anggota'),
]
KETUA_SENAT_TTD = 'Prof.Dr.Ir.H.M.Koesmawan,M.Sc,MBA,DBA'
KETUA_SENAT_NUPTK = '8046730631130043'
SEKRETARIS_SENAT_TTD = 'Rida Ista Sitepu, S.H., M.H'
SEKRETARIS_SENAT_NUPTK = '8247758659230213'
TEMPAT_RAPAT_SENAT = 'Ruang Meeting Gedung B Universitas Nusa Putra'

PIMPINAN_PT_DEFAULT = {
    'nama': 'Dr. Kurniawan, S.T., M.Si., M.M.',
    'nama_sk': 'Dr. Kurniawan, S.T., M.Si., M.M',
    'nama_pengantar': 'Dr. KURNIAWAN., ST., M.Si., MM',
    'nip': '-',
    'nip_pengantar': '01-0906-002',
    'nidn': '0410087407',
    'nuptk': '0142752653130173',
    'ttl': 'Sukabumi, 10 Agustus 1974',
    'pangkat_tmt': 'Pembina golongan IV/a, 01 Januari 2025',
    'jabatan_tmt': 'Lektor Kepala, 1 Juli 2022',
}

WAREK_1_DEFAULT = {
    'nama': 'Dr. Samsul Pahmi, M.P.d.',
    'nuptk': '3735766667130322',
    'jabatan': 'Warek 1 Bidang Akademik,',
}


# ==========================================
# HELPER FORMATTING TANGGAL & XML WORD
# ==========================================

def _safe_date(val):
    return val if isinstance(val, date) else date.today()


def format_tanggal_id(val, pad_day=False):
    if not val:
        return '-'
    day = f'{val.day:02d}' if pad_day else str(val.day)
    return f'{day} {BULAN_ID[val.month]} {val.year}'


def format_hari_tanggal_id(val):
    d = _safe_date(val)
    return f'{HARI_ID[d.weekday()]}, {format_tanggal_id(d)}'


def format_hari_tanggal_terbilang_id(val):
    d = _safe_date(val)
    hari = HARI_ID[d.weekday()]
    tgl = TERBILANG_TANGGAL.get(d.day, str(d.day))
    return f'{hari} {tgl} {BULAN_ID[d.month]} {d.year}'


def format_nomor_surat(nomor_custom, kode_tengah, tgl, default_dots='....'):
    custom = (nomor_custom or '').strip()
    if custom:
        return custom
    d = _safe_date(tgl)
    return f'{default_dots}/{kode_tengah}/{ROMAWI_BULAN[d.month]}/{d.year}'


def format_decimal_id(val, comma=False):
    if val is None:
        return '0.00'
    if not isinstance(val, Decimal):
        val = Decimal(str(val))
    s = f'{val:.2f}'
    return s.replace('.', ',') if comma else s


def _safe_filename(text):
    cleaned = re.sub(r'[^A-Za-z0-9._-]+', '_', (text or 'Dosen').strip())
    return cleaned.strip('_')[:80] or 'Dosen'


DEFAULT_FONT = 'Rockwell'
BODY_SIZE = 12
TITLE_SIZE = 14

# Margin aman agar konten tidak pernah menimpa kop surat atas (berakhir di ~3.82 cm)
# maupun footer akreditasi bawah (dimulai di ~25.49 cm / 4.21 cm dari bawah A4 29.7 cm).
LETTERHEAD_TOP_CM = 4.5
LETTERHEAD_BOTTOM_CM = 4.7
LETTERHEAD_LEFT_CM = 2.0
LETTERHEAD_RIGHT_CM = 2.0
LETTERHEAD_HEADER_CM = 1.27
LETTERHEAD_FOOTER_CM = 1.27


def _apply_style_font(style, name=DEFAULT_FONT, size=BODY_SIZE):
    style.font.name = name
    style.font.size = Pt(size)
    rPr = style.element.get_or_add_rPr()
    rFonts = rPr.find(qn('w:rFonts'))
    if rFonts is None:
        rFonts = OxmlElement('w:rFonts')
        rPr.insert(0, rFonts)
    for attr in ('w:ascii', 'w:hAnsi', 'w:cs', 'w:eastAsia'):
        rFonts.set(qn(attr), name)


def _set_font(run, size=BODY_SIZE, bold=False, italic=False, underline=False, color=None, name=DEFAULT_FONT):
    run.font.name = name
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    run.underline = underline
    if color:
        run.font.color.rgb = RGBColor(*color)
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn('w:rFonts'))
    if rFonts is None:
        rFonts = OxmlElement('w:rFonts')
        rPr.insert(0, rFonts)
    rFonts.set(qn('w:ascii'), name)
    rFonts.set(qn('w:hAnsi'), name)
    rFonts.set(qn('w:cs'), name)
    rFonts.set(qn('w:eastAsia'), name)


def _add_para(doc, text='', size=BODY_SIZE, bold=False, italic=False, underline=False,
              align=WD_ALIGN_PARAGRAPH.LEFT, space_before=0, space_after=4, line_spacing=1.15):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = line_spacing
    if text:
        r = p.add_run(text)
        _set_font(r, size=size, bold=bold, italic=italic, underline=underline)
    return p


def _set_cell_borders(cell, border_color='000000', sz='4', none_borders=False):
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = tcPr.find(qn('w:tcBorders'))
    if tcBorders is None:
        tcBorders = OxmlElement('w:tcBorders')
        tcPr.append(tcBorders)
    for edge in ('top', 'left', 'bottom', 'right'):
        el = tcBorders.find(qn(f'w:{edge}'))
        if el is None:
            el = OxmlElement(f'w:{edge}')
            tcBorders.append(el)
        if none_borders:
            el.set(qn('w:val'), 'none')
        else:
            el.set(qn('w:val'), 'single')
            el.set(qn('w:sz'), sz)
            el.set(qn('w:space'), '0')
            el.set(qn('w:color'), border_color)


def _set_table_borders(table, bordered=True, color='000000'):
    tblPr = table._tbl.tblPr
    tblBorders = tblPr.find(qn('w:tblBorders'))
    if tblBorders is not None:
        tblPr.remove(tblBorders)
    tblBorders = OxmlElement('w:tblBorders')
    for edge in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        el = OxmlElement(f'w:{edge}')
        if bordered:
            el.set(qn('w:val'), 'single')
            el.set(qn('w:sz'), '4')
            el.set(qn('w:space'), '0')
            el.set(qn('w:color'), color)
        else:
            el.set(qn('w:val'), 'none')
        tblBorders.append(el)
    tblPr.append(tblBorders)


def _set_cell_margins(cell, top=55, bottom=55, left=90, right=90):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement('w:tcMar')
    for side, val in (('top', top), ('bottom', bottom), ('left', left), ('right', right)):
        node = OxmlElement(f'w:{side}')
        node.set(qn('w:w'), str(val))
        node.set(qn('w:type'), 'dxa')
        tcMar.append(node)
    tcPr.append(tcMar)


def _set_cell_text(cell, text, size=BODY_SIZE, bold=False, italic=False, underline=False,
                   align=WD_ALIGN_PARAGRAPH.LEFT, color=None, space_after=0):
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.1
    r = p.add_run(text)
    _set_font(r, size=size, bold=bold, italic=italic, underline=underline, color=color)
    return p


def _set_row_cant_split(row):
    trPr = row._tr.get_or_add_trPr()
    if trPr.find(qn('w:cantSplit')) is None:
        trPr.append(OxmlElement('w:cantSplit'))


def _set_row_header(row):
    trPr = row._tr.get_or_add_trPr()
    if trPr.find(qn('w:tblHeader')) is None:
        trPr.append(OxmlElement('w:tblHeader'))


def _set_col_widths(table, widths_cm):
    table.autofit = False
    for row in table.rows:
        _set_row_cant_split(row)
        for idx, width in enumerate(widths_cm):
            if idx < len(row.cells):
                row.cells[idx].width = Cm(width)


def _new_letterhead_doc(
    top_cm=LETTERHEAD_TOP_CM,
    bottom_cm=LETTERHEAD_BOTTOM_CM,
    left_cm=LETTERHEAD_LEFT_CM,
    right_cm=LETTERHEAD_RIGHT_CM,
):
    if LETTERHEAD_DOCX.exists():
        doc = Document(str(LETTERHEAD_DOCX))
    else:
        doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.header_distance = Cm(LETTERHEAD_HEADER_CM)
    sec.footer_distance = Cm(LETTERHEAD_FOOTER_CM)
    sec.top_margin = Cm(top_cm)
    sec.bottom_margin = Cm(bottom_cm)
    sec.left_margin = Cm(left_cm)
    sec.right_margin = Cm(right_cm)
    _apply_style_font(doc.styles['Normal'], DEFAULT_FONT, BODY_SIZE)
    return doc


def _new_plain_doc(top_cm=2.0, bottom_cm=2.0, left_cm=2.0, right_cm=2.0):
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(top_cm)
    sec.bottom_margin = Cm(bottom_cm)
    sec.left_margin = Cm(left_cm)
    sec.right_margin = Cm(right_cm)
    _apply_style_font(doc.styles['Normal'], DEFAULT_FONT, BODY_SIZE)
    return doc


def _add_plain_next_page_section(doc, top_cm=2.0, bottom_cm=2.0, left_cm=2.0, right_cm=2.0):
    """Menambahkan halaman baru tanpa kop surat/footer untuk lampiran daftar hadir atau halaman lanjutan."""
    sec = doc.add_section(WD_SECTION.NEW_PAGE)
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(top_cm)
    sec.bottom_margin = Cm(bottom_cm)
    sec.left_margin = Cm(left_cm)
    sec.right_margin = Cm(right_cm)
    sec.header.is_linked_to_previous = False
    sec.footer.is_linked_to_previous = False
    for p in list(sec.header.paragraphs):
        p.clear()
    for p in list(sec.footer.paragraphs):
        p.clear()
    return sec


def _add_kv_table(doc, rows_data, widths=(5.8, 0.5, 10.7), size=BODY_SIZE, pad_v=22):
    table = doc.add_table(rows=len(rows_data), cols=3)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(table, bordered=False)
    for idx, (label, value) in enumerate(rows_data):
        row = table.rows[idx]
        for c in row.cells:
            _set_cell_margins(c, top=pad_v, bottom=pad_v, left=28, right=28)
            c.vertical_alignment = WD_ALIGN_VERTICAL.TOP
        _set_cell_text(row.cells[0], label, size=size)
        _set_cell_text(row.cells[1], ':', size=size, align=WD_ALIGN_PARAGRAPH.CENTER)
        _set_cell_text(row.cells[2], value or '-', size=size)
    _set_col_widths(table, widths)
    return table


def _dosen_identity_dict(pengajuan):
    d = pengajuan.dosen
    ttl_parts = []
    if d.tempat_lahir:
        ttl_parts.append(d.tempat_lahir)
    if d.tanggal_lahir:
        ttl_parts.append(format_tanggal_id(d.tanggal_lahir, pad_day=True))
    ttl = ', '.join(ttl_parts) if ttl_parts else '-'

    pangkat = d.pangkat_golongan or '-'
    if d.pangkat_golongan and d.tmt_pangkat_golongan:
        pangkat = f'{d.pangkat_golongan}, {format_tanggal_id(d.tmt_pangkat_golongan, pad_day=True)}'

    jabatan_awal = pengajuan.jabatan_asal or d.jabatan_normalisasi
    jabatan_tmt = jabatan_awal
    if d.tmt_jabatan_fungsional:
        jabatan_tmt = f'{jabatan_awal}, {format_tanggal_id(d.tmt_jabatan_fungsional, pad_day=True)}'

    nidn_nuptk = d.nidn or d.nuptk or '-'
    pendidikan = d.pendidikan_tertinggi or 'Magister (S2)'
    pendidikan_sk = pendidikan
    if d.tahun_lulus_tertinggi:
        pendidikan_sk = f'{pendidikan}, tahun {d.tahun_lulus_tertinggi}'

    return {
        'nama': d.nama_lengkap,
        'nip': d.nip or '-',
        'nidn': d.nidn or '-',
        'nuptk': d.nuptk or d.nidn or '-',
        'nidn_nuptk': nidn_nuptk,
        'status_dosen_tetap': d.status_dosen_tetap or 'Non PNS',
        'status_ikatan_kerja': 'Dosen Tetap',
        'jenis_kelamin': d.jenis_kelamin or '-',
        'sapaan': 'Saudari' if (d.jenis_kelamin or '').lower().startswith('p') else 'Saudara',
        'ttl': ttl,
        'pangkat_tmt': pangkat,
        'jabatan_awal': jabatan_awal,
        'jabatan_tmt': jabatan_tmt,
        'jabatan_tujuan': pengajuan.jabatan_tujuan or 'Lektor',
        'pendidikan': pendidikan,
        'pendidikan_sk': pendidikan_sk,
        'bidang_ilmu': pengajuan.bidang_ilmu or d.bidang_ilmu or '-',
        'fakultas': pengajuan.fakultas or d.fakultas or '-',
        'prodi': pengajuan.prodi or d.homebase_prodi or '-',
    }


def _to_bytes(doc):
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _add_signature_right(doc, lines, left_width=8.6, right_width=8.4, size=BODY_SIZE):
    tbl = doc.add_table(rows=1, cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl, bordered=False)
    _set_cell_text(tbl.rows[0].cells[0], '', size=size)
    cell = tbl.rows[0].cells[1]
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.15
    for idx, item in enumerate(lines):
        if idx > 0:
            p = cell.add_paragraph()
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.15
        text, bold, underline = item
        r = p.add_run(text)
        _set_font(r, size=size, bold=bold, underline=underline)
    _set_col_widths(tbl, (left_width, right_width))


# ==========================================
# 6 DOKUMEN JALUR LEKTOR KE ATAS (JAD PDDIKTI)
# ==========================================

def generate_ba_komite_docx(pengajuan):
    """Dokumen 1: BA Persetujuan Tim Komite Integritas Akademik + Daftar Hadir (2 hal)."""
    info = _dosen_identity_dict(pengajuan)
    tgl = _safe_date(pengajuan.tanggal_ba_komite)
    tgl_senat_fak = pengajuan.tanggal_ba_senat_fakultas or tgl
    nomor_komite = format_nomor_surat(pengajuan.nomor_ba_komite, 'BA-K/NPU', tgl)
    nomor_senat_fak = format_nomor_surat(pengajuan.nomor_ba_senat_fakultas, 'BA/NPU', tgl_senat_fak)

    doc = _new_letterhead_doc()
    _add_para(doc, 'BERITA ACARA PERSETUJUAN', size=TITLE_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=1)
    _add_para(doc, 'TIM KOMITE INTEGRITAS AKADEMIK', size=TITLE_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=1)
    _add_para(doc, f'NOMOR: {nomor_komite}', size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=10)

    fakultas_rujuk = info['fakultas'] if info['fakultas'] != '-' else 'Universitas Nusa Putra'
    _add_para(
        doc,
        f'Menindaklanjuti hasil Berita Acara Senat Fakultas {fakultas_rujuk} Universitas Nusa Putra '
        f'Nomor : {nomor_senat_fak} tanggal {format_tanggal_id(tgl_senat_fak)} '
        f'tentang persetujuan usulan kenaikan jabatan akademik dosen:',
        size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=6,
    )

    _add_kv_table(doc, [
        ('Nama', info['nama']),
        ('NIP', info['nip']),
        ('NIDN/NUPTK', info['nidn_nuptk']),
        ('Status dosen tetap', info['status_dosen_tetap']),
        ('Tempat, tanggal lahir', info['ttl']),
        ('Pangkat, golongan ruang, TMT', info['pangkat_tmt']),
        ('Jabatan, TMT', info['jabatan_tmt']),
        ('Pendidikan tertinggi', info['pendidikan']),
        ('Fakultas', info['fakultas']),
        ('Jurusan/program studi', info['prodi']),
    ], size=BODY_SIZE, pad_v=18)

    p = _add_para(doc, '', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_before=6, space_after=5)
    for txt, bld in [
        ('Untuk Kenaikan Jabatan Akademik Dosen ke ', False),
        (info['jabatan_tujuan'], True),
        (' dalam bidang ilmu penugasan keahlian/kompetensi/kepakaran ', False),
        (f"{info['bidang_ilmu']}.", True),
    ]:
        r = p.add_run(txt)
        _set_font(r, size=BODY_SIZE, bold=bld)

    p2 = _add_para(doc, '', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=5)
    for txt, bld in [
        (f'Tim Komite Integritas Akademik yang dihadiri sejumlah {len(KOMITE_MEMBERS_DEFAULT)} orang tim anggota Komite Integritas Akademik ', False),
        ('(dengan jumlah yang memenuhi kuorum)', True),
        (' sebagaimana daftar hadir terlampir.', False),
    ]:
        r = p2.add_run(txt)
        _set_font(r, size=BODY_SIZE, bold=bld)

    p3 = _add_para(doc, '', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=5)
    for txt, bld in [
        ('Tim Komite Integritas Akademik melakukan pertimbangan kembali berdasarkan penilaian atas ', False),
        ('integritas, kinerja, tanggung jawab dan tata krama (tidak ada pelanggaran integritas akademik)', True),
        (' dalam kehidupan kampus yang telah ditunjukkan oleh yang bersangkutan dalam melaksanakan Tridharma Perguruan Tinggi, sejak yang bersangkutan menduduki jabatan akademik terakhir sampai dengan rapat pemberian pertimbangan/persetujuan ini dilakukan.', False),
    ]:
        r = p3.add_run(txt)
        _set_font(r, size=BODY_SIZE, bold=bld)

    _add_para(
        doc,
        'Apabila di kemudian hari terbukti bahwa ada pelanggaran integritas akademik, maka Tim Komite '
        'Integritas Akademik ikut bertanggung jawab sesuai dengan Peraturan Menteri Pendidikan '
        'Kebudayaan, Riset dan Teknologi Nomor 39 Tahun 2021 tentang Integritas Akademik dalam '
        'Menghasilkan Karya Ilmiah.',
        size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=5,
    )
    _add_para(doc, 'Berita acara ini dibuat dengan sesungguhnya untuk dipergunakan sebagaimana mestinya.', size=BODY_SIZE, space_after=8)

    _add_signature_right(doc, [
        (f'Sukabumi, {format_tanggal_id(tgl)}', False, False),
        ('Ketua Tim,', False, False),
        ('', False, False),
        ('', False, False),
        ('', False, False),
        (KETUA_KOMITE_TTD, True, False),
        (f'NIDN/NUPTK: {KETUA_KOMITE_NUPTK}', False, False),
    ], left_width=8.6, right_width=8.4)

    # Halaman 2: Daftar Hadir Rapat Tim Komite Integritas Akademik
    _add_plain_next_page_section(doc)
    _add_para(doc, 'DAFTAR HADIR RAPAT TIM KOMITE INTEGRITAS AKADEMIK', size=TITLE_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=1)
    _add_para(doc, 'UNIVERSITAS NUSA PUTRA', size=TITLE_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=12)

    _add_kv_table(doc, [
        ('Hari, tanggal', format_hari_tanggal_id(tgl)),
        ('Tempat pelaksanaan', TEMPAT_RAPAT_KOMITE),
        ('Materi rapat', 'Pengusulan dan Penetapan kelayakan Kenaikan Jabatan Akademik Dosen di Lingkungan Universitas Nusa Putra'),
    ], widths=(4.6, 0.4, 12.0), size=BODY_SIZE, pad_v=20)
    _add_para(doc, '', space_after=6)

    tbl = doc.add_table(rows=len(KOMITE_MEMBERS_DEFAULT) + 1, cols=4)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl, bordered=True)
    _set_row_header(tbl.rows[0])
    headers = ['NO', 'NAMA', 'JABATAN', 'TANDATANGAN']
    for idx, h in enumerate(headers):
        _set_cell_margins(tbl.rows[0].cells[idx], top=80, bottom=80, left=65, right=65)
        _set_cell_text(tbl.rows[0].cells[idx], h, size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)

    for i, (nama_m, jab_m) in enumerate(KOMITE_MEMBERS_DEFAULT, start=1):
        row = tbl.rows[i]
        for c in row.cells:
            _set_cell_margins(c, top=80, bottom=80, left=65, right=65)
        _set_cell_text(row.cells[0], str(i), size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
        _set_cell_text(row.cells[1], nama_m, size=BODY_SIZE)
        _set_cell_text(row.cells[2], jab_m, size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
        _set_cell_text(row.cells[3], '', size=BODY_SIZE)
    _set_col_widths(tbl, (1.2, 7.6, 4.2, 4.0))

    _add_para(doc, '', space_after=10)
    _add_signature_right(doc, [
        (f'Sukabumi, {format_tanggal_id(tgl)}', False, False),
        ('Pimpinan Rapat,', False, False),
        ('', False, False),
        ('', False, False),
        ('', False, False),
        (KETUA_KOMITE_TTD, True, False),
        (f'NIDN/NUPTK : {KETUA_KOMITE_NUPTK}', False, False),
    ], left_width=8.6, right_width=8.4)

    return f'01_BA_Komite_{_safe_filename(info["nama"])}.docx', _to_bytes(doc)


def generate_pakta_keabsahan_docx(pengajuan):
    """Dokumen 2: Surat Pernyataan Pakta Integritas Keabsahan Karya Ilmiah (Dosen, tanpa kop)."""
    info = _dosen_identity_dict(pengajuan)
    tgl = _safe_date(pengajuan.tanggal_pakta_keabsahan)
    karya_list = list(pengajuan.karya_ilmiah.all())

    doc = _new_plain_doc(top_cm=2.2, bottom_cm=2.0)
    _add_para(doc, 'SURAT PERNYATAAN PAKTA INTEGRITAS', size=TITLE_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2)
    _add_para(doc, 'KEABSAHAN KARYA ILMIAH', size=TITLE_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=14)
    _add_para(doc, 'Yang bertandatangan dibawah ini:', size=BODY_SIZE, space_after=6)

    _add_kv_table(doc, [
        ('Nama', info['nama']),
        ('NIP', info['nip']),
        ('NIDN/NUPTK', info['nidn_nuptk']),
        ('Status dosen tetap', info['status_dosen_tetap']),
        ('Tempat, tanggal lahir', info['ttl']),
        ('Pangkat/golongan ruang, TMT', info['pangkat_tmt']),
        ('Jabatan, TMT', info['jabatan_tmt']),
        ('Pendidikan tertinggi', info['pendidikan']),
        ('Bidang Ilmu', info['bidang_ilmu']),
        ('Fakultas', info['fakultas']),
        ('Jurusan/Program Studi', info['prodi']),
    ], size=BODY_SIZE, pad_v=18)

    p = _add_para(doc, '', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_before=8, space_after=6)
    for txt, bld in [
        ('Dengan ini menyatakan bahwa ', False),
        ('semua Karya Ilmiah yang digunakan untuk usulan kenaikan jabatan akademik dosen telah memenuhi integritas akademik', True),
        (', di antara karya ilmiah tersebut ', False),
        ('sebagai pemenuhan persyaratan khusus', True),
        (' di bawah ini:', False),
    ]:
        r = p.add_run(txt)
        _set_font(r, size=BODY_SIZE, bold=bld)

    rows_n = max(1, len(karya_list))
    tbl = doc.add_table(rows=rows_n + 1, cols=4)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl, bordered=True)
    _set_row_header(tbl.rows[0])
    for idx, h in enumerate(['No', 'Karya Ilmiah', 'Judul', 'Tautan Karya Ilmiah']):
        _set_cell_margins(tbl.rows[0].cells[idx], top=70, bottom=70, left=60, right=60)
        _set_cell_text(tbl.rows[0].cells[idx], h, size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)

    if karya_list:
        for i, item in enumerate(karya_list, start=1):
            row = tbl.rows[i]
            for c in row.cells:
                _set_cell_margins(c, top=60, bottom=60, left=60, right=60)
            _set_cell_text(row.cells[0], str(i), size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
            _set_cell_text(row.cells[1], item.jenis_karya or '-', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
            _set_cell_text(row.cells[2], item.judul or '-', size=BODY_SIZE)
            _set_cell_text(row.cells[3], item.tautan or '-', size=BODY_SIZE, color=(5, 99, 193), underline=bool(item.tautan))
    else:
        row = tbl.rows[1]
        for idx, val in enumerate(['1', '-', '-', '-']):
            _set_cell_margins(row.cells[idx], top=60, bottom=60, left=60, right=60)
            _set_cell_text(row.cells[idx], val, size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
    _set_col_widths(tbl, (1.1, 3.0, 6.7, 6.2))

    _add_para(doc, '1.  Adalah benar karya saya sendiri dan tidak dihasilkan dengan cara melanggar integritas akademik.', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_before=8, space_after=3)
    _add_para(doc, '2.  Apabila dikemudian hari terbukti bahwa karya ilmiah ini bukan karya saya sendiri atau ada pelanggaran integritas akademik maka saya bersedia menerima sanksi sesuai ketentuan perundang-undangan yang berlaku.', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=6)
    _add_para(doc, 'Demikian surat pernyataan ini saya buat untuk dipergunakan sebagaimana mestinya.', size=BODY_SIZE, space_after=14)

    identitas_ttd = f'NIDN. {info["nidn"]}' if info['nidn'] != '-' else f'NUPTK. {info["nuptk"]}'
    _add_signature_right(doc, [
        (f'Sukabumi, {format_tanggal_id(tgl)}', False, False),
        ('Yang membuat pernyataan,', False, False),
        ('', False, False),
        ('', False, False),
        ('', False, False),
        (info['nama'], True, True),
        (identitas_ttd, True, False),
    ], left_width=8.6, right_width=8.4)

    return f'02_Pakta_Integritas_Keabsahan_{_safe_filename(info["nama"])}.docx', _to_bytes(doc)


def generate_pakta_validasi_docx(pengajuan):
    """Dokumen 3: Surat Pernyataan Pakta Integritas Pengesahan Hasil Validasi Karya Ilmiah (2 hal)."""
    info = _dosen_identity_dict(pengajuan)
    tgl = _safe_date(pengajuan.tanggal_pakta_validasi)
    nomor = format_nomor_surat(pengajuan.nomor_sper_validasi, 'Sper-PI/NPU', tgl)
    karya_list = list(pengajuan.karya_ilmiah.all())

    doc = _new_letterhead_doc()
    _add_para(doc, 'SURAT PERNYATAAN PAKTA INTEGRITAS', size=TITLE_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=1)
    _add_para(doc, 'PENGESAHAN HASIL VALIDASI KARYA ILMIAH', size=TITLE_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=1)
    _add_para(doc, f'NOMOR : {nomor}', size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=8)

    _add_para(doc, 'Yang bertandatangan dibawah ini, Pimpinan PT Universitas Nusa Putra:', size=BODY_SIZE, space_after=4)
    _add_kv_table(doc, [
        ('Nama', PIMPINAN_PT_DEFAULT['nama']),
        ('NIP', PIMPINAN_PT_DEFAULT['nip']),
        ('NIDN/NUPTK', PIMPINAN_PT_DEFAULT['nuptk']),
        ('Status ikatan kerja', 'Dosen Tetap'),
        ('Tempat, tanggal lahir', PIMPINAN_PT_DEFAULT['ttl']),
        ('Pangkat/golongan ruang, TMT', PIMPINAN_PT_DEFAULT['pangkat_tmt']),
        ('Jabatan, TMT', PIMPINAN_PT_DEFAULT['jabatan_tmt']),
    ], size=BODY_SIZE, pad_v=14)

    _add_para(
        doc,
        'Menyatakan dengan sebenarnya bahwa karya ilmiah yang diajukan sebagai bahan pertimbangan '
        'kelayakan kenaikan jabatan akademik dosen, atas nama:',
        size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_before=6, space_after=4,
    )
    _add_kv_table(doc, [
        ('Nama', info['nama']),
        ('NIP', info['nip']),
        ('NIDN/NUPTK', info['nidn_nuptk']),
        ('Status ikatan kerja', info['status_ikatan_kerja']),
        ('Tempat, tanggal lahir', info['ttl']),
        ('Pangkat/golongan ruang, TMT', info['pangkat_tmt']),
        ('Jabatan, TMT', info['jabatan_tmt']),
        ('Pendidikan tertinggi', info['pendidikan']),
        ('Bidang Ilmu/Mata Kuliah', info['bidang_ilmu']),
        ('Fakultas', info['fakultas']),
        ('Jurusan/Program Studi', info['prodi']),
    ], size=BODY_SIZE, pad_v=14)

    _add_para(doc, 'Dengan data Karya Ilmiah, seperti dibawah ini:', size=BODY_SIZE, space_before=6, space_after=4)
    rows_n = max(1, len(karya_list))
    tbl = doc.add_table(rows=rows_n + 1, cols=4)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl, bordered=True)
    _set_row_header(tbl.rows[0])
    for idx, h in enumerate(['No', 'Karya Ilmiah', 'Judul', 'Identitas Karya Ilmiah']):
        _set_cell_margins(tbl.rows[0].cells[idx], top=55, bottom=55, left=55, right=55)
        _set_cell_text(tbl.rows[0].cells[idx], h, size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)

    if karya_list:
        for i, item in enumerate(karya_list, start=1):
            row = tbl.rows[i]
            for c in row.cells:
                _set_cell_margins(c, top=50, bottom=50, left=55, right=55)
            _set_cell_text(row.cells[0], str(i), size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
            _set_cell_text(row.cells[1], item.jenis_karya or '-', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
            _set_cell_text(row.cells[2], item.judul or '-', size=BODY_SIZE)
            identitas_cell = row.cells[3]
            identitas_cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p_id = identitas_cell.paragraphs[0]
            p_id.paragraph_format.space_before = Pt(0)
            p_id.paragraph_format.space_after = Pt(0)
            p_id.paragraph_format.line_spacing = 1.08
            if item.identitas_karya:
                r1 = p_id.add_run(item.identitas_karya)
                _set_font(r1, size=BODY_SIZE)
            if item.tautan:
                if item.identitas_karya:
                    p_id.add_run('\n')
                r2 = p_id.add_run(item.tautan)
                _set_font(r2, size=BODY_SIZE, color=(5, 99, 193), underline=True)
            if not item.identitas_karya and not item.tautan:
                r0 = p_id.add_run('-')
                _set_font(r0, size=BODY_SIZE)
    else:
        row = tbl.rows[1]
        for idx, val in enumerate(['1', '-', '-', '-']):
            _set_cell_margins(row.cells[idx], top=50, bottom=50, left=55, right=55)
            _set_cell_text(row.cells[idx], val, size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
    _set_col_widths(tbl, (1.1, 2.9, 6.6, 6.4))

    p_val = _add_para(doc, '', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_before=6, space_after=4)
    for txt, bld in [
        ('Telah diperiksa dan divalidasi dengan baik bahwa karya ilmiah tersebut telah ', False),
        ('memenuhi syarat kaidah ilmiah, norma akademis, dan norma hukum (tidak ada pelanggaran integritas akademik)', True),
        (' sesuai dengan Peraturan Menteri Pendidikan, Kebudayaan, Riset dan Teknologi Nomor 39 Tahun 2021 tentang Integritas Akademik dalam Menghasilkan Karya Ilmiah.', False),
    ]:
        r = p_val.add_run(txt)
        _set_font(r, size=BODY_SIZE, bold=bld)

    # Halaman lanjutan tanpa kop: pernyataan penutup & tanda tangan Pimpinan
    _add_plain_next_page_section(doc)
    _add_para(
        doc,
        'Apabila dikemudian hari terbukti ada pelanggaran integritas akademik dalam karya ilmiah tersebut, '
        'maka kami ikut bertanggung jawab sesuai dengan Peraturan Menteri Pendidikan, Kebudayaan, Riset dan '
        'Teknologi Nomor 39 Tahun 2021 tentang Integritas Akademik dalam Menghasilkan Karya Ilmiah.',
        size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=8,
    )
    _add_para(doc, 'Demikian surat pernyataan ini saya buat untuk dipergunakan sebagaimana mestinya.', size=BODY_SIZE, space_after=18)

    _add_signature_right(doc, [
        (f'Sukabumi, {format_tanggal_id(tgl)}', False, False),
        ('Pimpinan,', False, False),
        ('', False, False),
        ('', False, False),
        ('', False, False),
        (PIMPINAN_PT_DEFAULT['nama_sk'], True, True),
        (f'NUPTK: {PIMPINAN_PT_DEFAULT["nuptk"]}', False, False),
    ], left_width=8.6, right_width=8.4)

    return f'03_Pakta_Integritas_Validasi_{_safe_filename(info["nama"])}.docx', _to_bytes(doc)


def generate_ba_senat_docx(pengajuan):
    """Dokumen 4: BA Persetujuan Senat + Daftar Hadir Rapat Senat (2 hal)."""
    info = _dosen_identity_dict(pengajuan)
    tgl = _safe_date(pengajuan.tanggal_ba_senat)
    nomor = format_nomor_surat(pengajuan.nomor_ba_senat, 'BA/NPU', tgl)
    proporsi = (pengajuan.proporsi_penelitian or '40%').strip()

    doc = _new_plain_doc(top_cm=1.5, bottom_cm=1.8, left_cm=2.0, right_cm=2.0)
    if CREST_TOP_PNG.exists():
        p_logo = _add_para(doc, '', align=WD_ALIGN_PARAGRAPH.CENTER, space_after=4)
        p_logo.add_run().add_picture(str(CREST_TOP_PNG), width=Cm(2.1))

    _add_para(doc, 'BERITA ACARA PERSETUJUAN SENAT', size=TITLE_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=1)
    _add_para(doc, f'NOMOR : {nomor}', size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=8)

    p1 = _add_para(doc, '', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=6)
    for txt, bld in [
        ('Pada hari ini ', False),
        (format_hari_tanggal_terbilang_id(tgl), True),
        (f', Senat Universitas Nusa Putra yang dihadiri sejumlah {len(SENAT_MEMBERS_DEFAULT)} orang anggota senat ', False),
        ('(dengan jumlah yang memenuhi kuorum)', True),
        (' sebagaimana daftar hadir terlampir, telah melakukan rapat pemberian pertimbangan/persetujuan pengajuan Kenaikan Jabatan Akademik kepada:', False),
    ]:
        r = p1.add_run(txt)
        _set_font(r, size=BODY_SIZE, bold=bld)

    _add_kv_table(doc, [
        ('Nama', info['nama']),
        ('NIP', info['nip']),
        ('NIDN/NUPTK', info['nidn_nuptk']),
        ('Status dosen tetap', info['status_dosen_tetap']),
        ('Tempat, tanggal lahir', info['ttl']),
        ('Pangkat/golongan ruang, TMT', info['pangkat_tmt']),
        ('Jabatan, TMT', info['jabatan_tmt']),
        ('Pendidikan tertinggi', info['pendidikan']),
        ('Bidang Ilmu', info['bidang_ilmu']),
        ('Fakultas', info['fakultas']),
        ('Jurusan/Program Studi', info['prodi']),
    ], size=BODY_SIZE, pad_v=14)

    p2 = _add_para(doc, '', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_before=5, space_after=4)
    for txt, bld in [
        ('Untuk Kenaikan Jabatan Akademik Dosen ke ', False),
        (info['jabatan_tujuan'], True),
        (' dalam bidang ilmu penugasan keahlian/kompetensi/kepakaran ', False),
        (f"{info['bidang_ilmu']}.", True),
    ]:
        r = p2.add_run(txt)
        _set_font(r, size=BODY_SIZE, bold=bld)

    _add_para(
        doc,
        f'Hasil pertimbangan diberikan berdasarkan penilaian atas integritas, kinerja, tanggung jawab, dan '
        f'tata krama dalam kehidupan kampus yang telah ditetapkan oleh yang bersangkutan dalam melaksanakan '
        f'tridharma Perguruan Tinggi sejak yang bersangkutan menduduki jabatan akademik terakhir sampai '
        f'dengan rapat pemberian pertimbangan persetujuan ini dilaksanakan, dengan hasil penilaian proporsi '
        f'penelitian {proporsi} dari total kebutuhan kenaikan jabatan.',
        size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=4,
    )
    _add_para(
        doc,
        'Apabila di kemudian hari terbukti bahwa ada pelanggaran integritas akademik maka Tim Senat ikut '
        'bertanggung jawab sesuai dengan Peraturan Menteri Pendidikan, Kebudayaan, Riset, dan Teknologi '
        'Nomor 39 Tahun 2021 tentang Integritas Akademik dalam Menghasilkan Karya Ilmiah.',
        size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=4,
    )
    _add_para(doc, 'Berita acara ini dibuat dengan sesungguhnya untuk dipergunakan sebagaimana mestinya.', size=BODY_SIZE, space_after=6)

    # Tanda tangan 2 kolom: Sekretaris & Ketua Senat
    ttd_tbl = doc.add_table(rows=1, cols=2)
    ttd_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(ttd_tbl, bordered=False)
    for cell, lines in [
        (ttd_tbl.rows[0].cells[0], [
            ('', False),
            ('Sekretaris,', False),
            ('', False),
            ('', False),
            ('', False),
            (SEKRETARIS_SENAT_TTD, True),
            (f'NUPTK. {SEKRETARIS_SENAT_NUPTK}', False),
        ]),
        (ttd_tbl.rows[0].cells[1], [
            (f'Sukabumi, {format_tanggal_id(tgl)}', False),
            ('Ketua Senat,', False),
            ('', False),
            ('', False),
            ('', False),
            (KETUA_SENAT_TTD, True),
            (f'NUPTK. {KETUA_SENAT_NUPTK}', False),
        ]),
    ]:
        p_c = cell.paragraphs[0]
        p_c.paragraph_format.space_before = Pt(0)
        p_c.paragraph_format.space_after = Pt(0)
        p_c.paragraph_format.line_spacing = 1.12
        for idx_l, (txt, bld) in enumerate(lines):
            if idx_l > 0:
                p_c = cell.add_paragraph()
                p_c.paragraph_format.space_before = Pt(0)
                p_c.paragraph_format.space_after = Pt(0)
                p_c.paragraph_format.line_spacing = 1.12
            r = p_c.add_run(txt)
            _set_font(r, size=BODY_SIZE, bold=bld)
    _set_col_widths(ttd_tbl, (8.2, 8.8))

    _add_para(doc, 'Anggota Senat', size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=6, space_after=4)
    # 2 kolom tanda tangan anggota senat (1-5 kiri, 6-10 kanan)
    mem_tbl = doc.add_table(rows=5, cols=4)
    mem_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(mem_tbl, bordered=False)
    for row_i in range(5):
        left_idx = row_i
        right_idx = row_i + 5
        row = mem_tbl.rows[row_i]
        for c in row.cells:
            _set_cell_margins(c, top=22, bottom=22, left=18, right=18)
        _set_cell_text(row.cells[0], f'{left_idx + 1}. {SENAT_MEMBERS_DEFAULT[left_idx][0]}', size=BODY_SIZE)
        _set_cell_text(row.cells[1], '..........', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.RIGHT)
        if right_idx < len(SENAT_MEMBERS_DEFAULT):
            _set_cell_text(row.cells[2], f'{right_idx + 1}. {SENAT_MEMBERS_DEFAULT[right_idx][0]}', size=BODY_SIZE)
            _set_cell_text(row.cells[3], '..........', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.RIGHT)
    _set_col_widths(mem_tbl, (6.5, 2.0, 6.5, 2.0))

    # Halaman 2: Daftar Hadir Rapat Senat
    _add_plain_next_page_section(doc)
    _add_para(doc, 'DAFTAR HADIR RAPAT SENAT UNIVERSITAS NUSA PUTRA', size=TITLE_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=12)
    _add_kv_table(doc, [
        ('Hari, tanggal', format_hari_tanggal_id(tgl)),
        ('Tempat pelaksanaan', TEMPAT_RAPAT_SENAT),
        ('Materi rapat', 'Pengusulan dan penetapan kelayakan kenaikan Jabatan Akademik Dosen di lingkungan Universitas Nusa Putra'),
    ], widths=(4.6, 0.4, 12.0), size=BODY_SIZE, pad_v=20)
    _add_para(doc, '', space_after=6)

    tbl = doc.add_table(rows=len(SENAT_MEMBERS_DEFAULT) + 1, cols=4)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(tbl, bordered=True)
    _set_row_header(tbl.rows[0])
    for idx, h in enumerate(['NO', 'NAMA', 'JABATAN', 'TANDA TANGAN']):
        _set_cell_margins(tbl.rows[0].cells[idx], top=80, bottom=80, left=65, right=65)
        _set_cell_text(tbl.rows[0].cells[idx], h, size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    for i, (nama_m, jab_m) in enumerate(SENAT_MEMBERS_DEFAULT, start=1):
        row = tbl.rows[i]
        for c in row.cells:
            _set_cell_margins(c, top=80, bottom=80, left=65, right=65)
        _set_cell_text(row.cells[0], str(i), size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
        _set_cell_text(row.cells[1], nama_m, size=BODY_SIZE)
        _set_cell_text(row.cells[2], jab_m, size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
        _set_cell_text(row.cells[3], '', size=BODY_SIZE)
    _set_col_widths(tbl, (1.2, 7.6, 4.2, 4.0))

    _add_para(doc, '', space_after=10)
    _add_signature_right(doc, [
        (f'Sukabumi, {format_tanggal_id(tgl)}', False, False),
        ('Pemimpin rapat,', False, False),
        ('', False, False),
        ('', False, False),
        ('', False, False),
        (KETUA_SENAT_TTD, True, False),
        (f'NIDN/NUPTK. {KETUA_SENAT_NUPTK}', False, False),
    ], left_width=8.2, right_width=8.8)

    return f'04_BA_Senat_{_safe_filename(info["nama"])}.docx', _to_bytes(doc)


def generate_surat_pengantar_docx(pengajuan):
    """Dokumen 5: Surat Pengantar Pengusulan Jabatan Fungsional Dosen ke Kepala LLDIKTI IV (1 hal)."""
    info = _dosen_identity_dict(pengajuan)
    tgl = _safe_date(pengajuan.tanggal_surat_pengantar)
    nomor = format_nomor_surat(pengajuan.nomor_surat_pengantar, 'Spn/NPU', tgl)

    doc = _new_letterhead_doc()

    # Baris Nomor/Lampiran/Perihal di kiri + Tanggal di kanan
    hdr = doc.add_table(rows=3, cols=4)
    hdr.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(hdr, bordered=False)
    for row in hdr.rows:
        for c in row.cells:
            _set_cell_margins(c, top=12, bottom=12, left=20, right=20)
            c.vertical_alignment = WD_ALIGN_VERTICAL.TOP
    _set_cell_text(hdr.rows[0].cells[0], 'Nomor', size=BODY_SIZE)
    _set_cell_text(hdr.rows[0].cells[1], ':', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
    _set_cell_text(hdr.rows[0].cells[2], nomor, size=BODY_SIZE)
    _set_cell_text(hdr.rows[0].cells[3], f'Sukabumi, {format_tanggal_id(tgl)}', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.RIGHT)
    _set_cell_text(hdr.rows[1].cells[0], 'Lampiran', size=BODY_SIZE)
    _set_cell_text(hdr.rows[1].cells[1], ':', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
    _set_cell_text(hdr.rows[1].cells[2], '1 Bundel Dokumen', size=BODY_SIZE)
    _set_cell_text(hdr.rows[2].cells[0], 'Perihal', size=BODY_SIZE)
    _set_cell_text(hdr.rows[2].cells[1], ':', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
    _set_cell_text(hdr.rows[2].cells[2], 'Pengusulan Jabatan Fungsional Dosen', size=BODY_SIZE, bold=True)
    _set_col_widths(hdr, (2.4, 0.4, 8.4, 5.8))

    _add_para(doc, 'Kepada yang terhormat,', size=BODY_SIZE, space_before=10, space_after=1)
    _add_para(doc, 'Kepala LLDIKTI IV', size=BODY_SIZE, bold=True, space_after=1)
    _add_para(doc, 'Jawa Barat dan Banten', size=BODY_SIZE, bold=True, space_after=1)
    _add_para(doc, 'Jl. Penghulu Hasan Mustafa No.38 Bandung', size=BODY_SIZE, bold=True, space_after=8)

    _add_para(doc, 'Dengan hormat,', size=BODY_SIZE, space_after=3)
    _add_para(
        doc,
        '        Bersama ini kami sampaikan usulan penilaian penetapan angka kredit dan kenaikan '
        'jabatan fungsional dosen Universitas Nusa Putra dengan pengusulan.',
        size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=6,
    )

    _add_kv_table(doc, [
        ('Nama', info['nama']),
        ('Jabatan Sebelumnya', info['jabatan_awal']),
        ('Jabatan yang Diusulkan', info['jabatan_tujuan']),
        ('Jurusan', info['prodi']),
    ], widths=(5.5, 0.5, 11.0), size=BODY_SIZE, pad_v=14)

    _add_para(doc, 'Kami menyetujui kenaikan jabatan atau pangkat tersebut mengingat yang bersangkutan :', size=BODY_SIZE, space_before=6, space_after=2)
    for alasan in [
        '1. Telah cukup memiliki masa jabatan akademik/fungsional dosen sesuai ketentuan yang berlaku;',
        '2. Telah memenuhi angka kredit yang dipersyaratkan sesuai ketentuan yang berlaku;',
        '3. Telah bekerja dengan baik dan melaksanakan Tridharma Perguruan Tinggi pada Universitas Nusa Putra.',
    ]:
        _add_para(doc, alasan, size=BODY_SIZE, space_after=1, line_spacing=1.12)

    _add_para(doc, 'Sebagai bahan pertimbangan kami lampirkan :', size=BODY_SIZE, space_before=4, space_after=2)
    for lamp in [
        '1.  DUPAK yang telah ditanda tangani oleh pejabat yang berwenang;',
        '2.  Surat pernyataan Melaksanakan Kegiatan Pendidikan dan pengajaran;',
        '3.  Surat pernyataan Melaksanakan Kegiatan penelitian;',
        '4.  Surat pernyataan Melaksanakan Kegiatan Pengabdian pada Masyarakat;',
        '5.  Surat pernyataan Melaksanakan Kegiatan Penunjang Tridharma Perguruan Tinggi;',
        '6.  Berita Acara Pertimbangan/Persetujuan Senat Perguruan Tinggi;',
        '7.  Daftar Hadir Anggota Senat;',
        '8.  Berita Acara Pertimbangan/Persetujuan Tim Komite Perguruan Tinggi;',
        '9.  Lembar hasil penilaian Karya Ilmiah;',
        '10. Surat Pernyataan Reviewer Internal.',
    ]:
        _add_para(doc, lamp, size=BODY_SIZE, space_after=1, line_spacing=1.1)

    _add_para(doc, 'Demikian hal ini kami sampaikan. Atas perhatian dan kerjasamanya kami ucapkan terimakasih.', size=BODY_SIZE, space_before=6, space_after=8)

    _add_para(doc, 'Rektor Universitas Nusa Putra', size=BODY_SIZE, space_after=36)
    _add_para(doc, PIMPINAN_PT_DEFAULT['nama_pengantar'], size=BODY_SIZE, bold=True, underline=True, space_after=1)
    _add_para(doc, f'NIP. {PIMPINAN_PT_DEFAULT["nip_pengantar"]}', size=BODY_SIZE, space_after=8)

    _add_para(doc, 'Tembusan:', size=BODY_SIZE, space_after=1)
    _add_para(doc, '1.  Ketua Yayasan Perguruan Nusa Putra Sukabumi', size=BODY_SIZE, space_after=1)
    _add_para(doc, '2.  Arsip', size=BODY_SIZE, space_after=0)

    return f'05_Surat_Pengantar_Jafung_{_safe_filename(info["nama"])}.docx', _to_bytes(doc)


def generate_pernyataan_pimpinan_docx(pengajuan):
    """Dokumen 6: Surat Pernyataan Pimpinan Perguruan Tinggi (1 hal)."""
    info = _dosen_identity_dict(pengajuan)
    tgl = _safe_date(pengajuan.tanggal_pernyataan_pimpinan)
    nomor = format_nomor_surat(pengajuan.nomor_sper_pimpinan, 'Sper-PI/NPU', tgl)

    doc = _new_letterhead_doc()
    _add_para(doc, 'SURAT PERNYATAAN PIMPINAN PERGURUAN TINGGI', size=TITLE_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=1)
    _add_para(doc, f'NOMOR : {nomor}', size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=8)

    _add_para(doc, 'Yang bertandatangan dibawah ini, Pimpinan PT Universitas Nusa Putra:', size=BODY_SIZE, space_after=4)
    _add_kv_table(doc, [
        ('Nama', PIMPINAN_PT_DEFAULT['nama']),
        ('NIP', PIMPINAN_PT_DEFAULT['nip']),
        ('NIDN/NUPTK', PIMPINAN_PT_DEFAULT['nuptk']),
        ('Status dosen tetap', 'Non PNS'),
        ('Tempat, tanggal lahir', PIMPINAN_PT_DEFAULT['ttl']),
        ('Pangkat/golongan ruang, TMT', PIMPINAN_PT_DEFAULT['pangkat_tmt']),
        ('Jabatan, TMT', PIMPINAN_PT_DEFAULT['jabatan_tmt']),
    ], size=BODY_SIZE, pad_v=14)

    _add_para(
        doc,
        'Menyatakan dengan sebenarnya bahwa seluruh dokumen persyaratan yang diajukan sebagai bahan '
        'pertimbangan kelayakan kenaikan jabatan akademik dosen, atas nama:',
        size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_before=6, space_after=4,
    )
    _add_kv_table(doc, [
        ('Nama', info['nama']),
        ('NIP', info['nip']),
        ('NIDN/NUPTK', info['nidn_nuptk']),
        ('Status dosen tetap', info['status_dosen_tetap']),
        ('Tempat, tanggal lahir', info['ttl']),
        ('Pangkat/golongan ruang, TMT', info['pangkat_tmt']),
        ('Jabatan, TMT', info['jabatan_tmt']),
        ('Pendidikan tertinggi', info['pendidikan']),
        ('Bidang Ilmu', info['bidang_ilmu']),
        ('Fakultas', info['fakultas']),
        ('Jurusan/Program Studi', info['prodi']),
    ], size=BODY_SIZE, pad_v=14)

    _add_para(
        doc,
        'Telah diperiksa dan divalidasi dengan baik bahwa seluruh dokumen yang diajukan adalah benar dan '
        'dapat kami pertanggungjawabkan sesuai ketentuan yang berlaku, baik dalam proses perolehannya '
        'maupun hal-hal yang berkaitan dengan dokumen yang bersangkutan.',
        size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_before=6, space_after=4,
    )
    _add_para(
        doc,
        'Apabila dikemudian hari terbukti ada pelanggaran integritas akademik terhadap dokumen tersebut, '
        'maka kami bersedia menerima sanksi sesuai dengan ketentuan peraturan perundang-undangan, dan '
        'bersedia mempertanggungjawabkan secara hukum sesuai dengan peraturan yang berlaku, serta menerima '
        'bahwa proses kenaikan jabatan akademik di PT akan ditangguhkan hingga periode kenaikan jabatan berikutnya.',
        size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=4,
    )
    _add_para(doc, 'Demikian surat pernyataan ini saya buat untuk dipergunakan sebagaimana mestinya.', size=BODY_SIZE, space_after=8)

    _add_signature_right(doc, [
        (f'Sukabumi, {format_tanggal_id(tgl)}', False, False),
        ('Pimpinan,', False, False),
        ('', False, False),
        ('', False, False),
        ('', False, False),
        (PIMPINAN_PT_DEFAULT['nama'], True, True),
        (f'NUPTK: {PIMPINAN_PT_DEFAULT["nuptk"]}', False, False),
    ], left_width=8.6, right_width=8.4)

    return f'06_Surat_Pernyataan_Pimpinan_{_safe_filename(info["nama"])}.docx', _to_bytes(doc)


# ==========================================
# 4 DOKUMEN PENETAPAN KHUSUS ASISTEN AHLI (AA)
# ==========================================

def generate_aa_pak_prestasi_docx(pengajuan):
    """AA Dokumen 1: Format PAK Prestasi (1 hal, TTD Warek 1)."""
    info = _dosen_identity_dict(pengajuan)
    tgl = _safe_date(pengajuan.tanggal_pak_prestasi)
    items = list(pengajuan.item_pak_prestasi.all())
    total_ak = pengajuan.total_ak_prestasi

    doc = _new_letterhead_doc()
    _add_para(doc, 'Format PAK Prestasi', size=TITLE_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=8)

    # Tabel I: Keterangan Perorangan
    rows_info = [
        ('1.', 'Nama', f': {info["nama"]}'),
        ('2.', 'Nip/Nuptk/Nidn', f': {info["nuptk"]}'),
        ('3.', 'Tempat/Tanggal Lahir', f': {info["ttl"]}'),
        ('4.', 'Jenis Kelamin', f': {info["jenis_kelamin"]}'),
        ('5.', 'Pendidikan Terakhir', f': {info["pendidikan"]}'),
        ('6.', 'Jabatan/Tmt', f': {info["jabatan_awal"]}'),
        ('7.', 'Golongan Ruang/Tmt', f': {info["pangkat_tmt"]}' if info['pangkat_tmt'] != '-' else '-'),
        ('8.', 'Masa Kerja Golongan/Masa Jabatan', pengajuan.masa_kerja_jabatan or '-'),
        ('9.', 'Unit Kerja', ': Universitas Nusa Putra'),
    ]
    t1 = doc.add_table(rows=len(rows_info) + 1, cols=3)
    t1.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(t1, bordered=True)
    _set_row_header(t1.rows[0])
    _set_cell_margins(t1.rows[0].cells[0], top=55, bottom=55, left=60, right=60)
    _set_cell_text(t1.rows[0].cells[0], 'I', size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    merged_hdr = t1.rows[0].cells[1].merge(t1.rows[0].cells[2])
    _set_cell_margins(merged_hdr, top=55, bottom=55, left=70, right=70)
    _set_cell_text(merged_hdr, 'Keterangan Perorangan', size=BODY_SIZE, bold=True)
    for idx, (no, lbl, val) in enumerate(rows_info, start=1):
        row = t1.rows[idx]
        for c in row.cells:
            _set_cell_margins(c, top=42, bottom=42, left=60, right=60)
        _set_cell_text(row.cells[0], no, size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
        _set_cell_text(row.cells[1], lbl, size=BODY_SIZE)
        _set_cell_text(row.cells[2], val, size=BODY_SIZE)
    _set_col_widths(t1, (1.2, 6.4, 9.4))

    _add_para(doc, '', space_after=8)

    # Tabel II: Rincian AK Prestasi per Tahun
    rows_n = max(1, len(items))
    t2 = doc.add_table(rows=rows_n + 2, cols=4)
    t2.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(t2, bordered=True)
    _set_row_header(t2.rows[0])
    for idx, h in enumerate(['Tahun', 'Batasan AK Prestasi', 'AK Prestasi', 'Keterangan AK Prestasi']):
        _set_cell_margins(t2.rows[0].cells[idx], top=65, bottom=65, left=60, right=60)
        _set_cell_text(t2.rows[0].cells[idx], h, size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)

    if items:
        for i, it in enumerate(items, start=1):
            row = t2.rows[i]
            for c in row.cells:
                _set_cell_margins(c, top=50, bottom=50, left=60, right=60)
            _set_cell_text(row.cells[0], str(it.tahun), size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
            _set_cell_text(row.cells[1], format_decimal_id(it.batasan_ak), size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
            _set_cell_text(row.cells[2], format_decimal_id(it.ak_prestasi), size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
            _set_cell_text(row.cells[3], it.keterangan or 'Sesuai dalam Batasan AK', size=BODY_SIZE)
    else:
        row = t2.rows[1]
        for idx, v in enumerate(['-', '0.00', '0.00', 'Sesuai dalam Batasan AK']):
            _set_cell_margins(row.cells[idx], top=50, bottom=50, left=60, right=60)
            _set_cell_text(row.cells[idx], v, size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)

    # Baris Total
    tot_row = t2.rows[rows_n + 1]
    merged_tot = tot_row.cells[0].merge(tot_row.cells[1])
    _set_cell_margins(merged_tot, top=60, bottom=60, left=60, right=60)
    _set_cell_text(merged_tot, 'TOTAL AK PRESTASI', size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    _set_cell_margins(tot_row.cells[2], top=60, bottom=60, left=60, right=60)
    _set_cell_text(tot_row.cells[2], format_decimal_id(total_ak), size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
    _set_cell_margins(tot_row.cells[3], top=60, bottom=60, left=60, right=60)
    proporsi_aa = (pengajuan.proporsi_penelitian_aa or '20.83%').strip()
    kesimpulan = (pengajuan.kesimpulan_pak_prestasi or 'Memenuhi proporsi AK Penelitian').strip()
    _set_cell_text(
        tot_row.cells[3],
        f'Proporsi Penelitian: {proporsi_aa}\nKesimpulan:\n{kesimpulan}',
        size=BODY_SIZE,
    )
    _set_col_widths(t2, (2.2, 4.2, 3.2, 7.4))

    _add_para(doc, '', space_after=14)
    _add_para(doc, 'Ditetapkan di Sukabumi', size=BODY_SIZE, space_after=1)
    _add_para(doc, f'Pada tanggal {format_tanggal_id(tgl, pad_day=True)}', size=BODY_SIZE, space_after=1)
    _add_para(doc, WAREK_1_DEFAULT['jabatan'], size=BODY_SIZE, space_after=48)
    _add_para(doc, WAREK_1_DEFAULT['nama'], size=BODY_SIZE, underline=True, space_after=1)
    _add_para(doc, f'NUPTK: {WAREK_1_DEFAULT["nuptk"]}', size=BODY_SIZE, space_after=0)

    return f'AA_01_Format_PAK_Prestasi_{_safe_filename(info["nama"])}.docx', _to_bytes(doc)


def generate_aa_konversi_ak_docx(pengajuan):
    """AA Dokumen 2: Konversi Predikat Kinerja ke Angka Kredit Jabatan Fungsional Asisten Ahli (1 hal)."""
    info = _dosen_identity_dict(pengajuan)
    tgl = _safe_date(pengajuan.tanggal_konversi_ak)
    nomor = format_nomor_surat(pengajuan.nomor_konversi_ak, 'AK-1/UNP', tgl)
    items = list(pengajuan.item_konversi_kinerja.all())
    total_ak = pengajuan.total_ak_konversi
    periode_teks = (pengajuan.periode_konversi or f'01 Januari {tgl.year} s.d. 31 Desember {tgl.year}').strip()

    doc = _new_letterhead_doc()
    _add_para(doc, 'KONVERSI PREDIKAT KINERJA KE ANGKA KREDIT', size=TITLE_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=1)
    _add_para(doc, 'JABATAN FUNGSIONAL ASISTEN AHLI', size=TITLE_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=1)
    _add_para(doc, f'NOMOR : {nomor}', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=10)

    # Tabel Pejabat Fungsional yang Dinilai
    rows_pf = [
        ('1', 'Nama', f': {info["nama"]}'),
        ('2', 'NIP/NUPTK', f': {info["nuptk"]}'),
        ('3', 'Tempat / Tanggal Lahir', f': {info["ttl"]}'),
        ('4', 'Jenis Kelamin', f': {info["jenis_kelamin"]}'),
        ('5', 'Pangkat / Golongan Ruang / TMT', f': {info["pangkat_tmt"]}'),
        ('6', 'Jabatan/TMT', f': {info["jabatan_awal"]}'),
        ('7', 'Kepakaran/Bidang Ilmu', f': {info["bidang_ilmu"]}'),
        ('8', 'Unit Kerja', ': Universitas Nusa Putra'),
    ]
    t1 = doc.add_table(rows=len(rows_pf) + 2, cols=3)
    t1.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(t1, bordered=True)
    m_inst = t1.rows[0].cells[0].merge(t1.rows[0].cells[1])
    _set_cell_margins(m_inst, top=50, bottom=50, left=60, right=60)
    _set_cell_text(m_inst, 'Instansi : Universitas Nusa Putra', size=BODY_SIZE)
    _set_cell_margins(t1.rows[0].cells[2], top=50, bottom=50, left=60, right=60)
    p_per = t1.rows[0].cells[2].paragraphs[0]
    p_per.paragraph_format.space_before = Pt(0)
    p_per.paragraph_format.space_after = Pt(0)
    r_p1 = p_per.add_run('Periode:\n')
    _set_font(r_p1, size=BODY_SIZE)
    r_p2 = p_per.add_run(periode_teks)
    _set_font(r_p2, size=BODY_SIZE, bold=True)

    m_sub = t1.rows[1].cells[0].merge(t1.rows[1].cells[1])
    _set_cell_margins(m_sub, top=45, bottom=45, left=60, right=60)
    _set_cell_text(m_sub, 'PEJABAT FUNGSIONAL YANG DINILAI', size=BODY_SIZE, bold=True)
    _set_cell_margins(t1.rows[1].cells[2], top=45, bottom=45, left=60, right=60)
    _set_cell_text(t1.rows[1].cells[2], '', size=BODY_SIZE)

    for idx, (no, lbl, val) in enumerate(rows_pf, start=2):
        row = t1.rows[idx]
        for c in row.cells:
            _set_cell_margins(c, top=35, bottom=35, left=60, right=60)
        _set_cell_text(row.cells[0], no, size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
        _set_cell_text(row.cells[1], lbl, size=BODY_SIZE)
        _set_cell_text(row.cells[2], val, size=BODY_SIZE)
    _set_col_widths(t1, (1.1, 6.5, 9.4))

    _add_para(doc, 'KONVERSI PREDIKAT KINERJA KE ANGKA KREDIT', size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=12, space_after=6)

    rows_n = max(1, len(items))
    t2 = doc.add_table(rows=rows_n + 2, cols=4)
    t2.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(t2, bordered=True)
    _set_row_header(t2.rows[0])
    for idx, h in enumerate(['Predikat', 'Prosentase', 'Koefisien per tahun', 'Angka kredit yang didapat']):
        _set_cell_margins(t2.rows[0].cells[idx], top=60, bottom=60, left=55, right=55)
        _set_cell_text(t2.rows[0].cells[idx], h, size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)

    if items:
        for i, it in enumerate(items, start=1):
            row = t2.rows[i]
            for c in row.cells:
                _set_cell_margins(c, top=45, bottom=45, left=55, right=55)
            _set_cell_text(row.cells[0], it.predikat, size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
            _set_cell_text(row.cells[1], it.prosentase, size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
            koef_str = str(it.koefisien).rstrip('0').rstrip('.').replace('.', ',')
            _set_cell_text(row.cells[2], koef_str, size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
            _set_cell_text(row.cells[3], format_decimal_id(it.angka_kredit), size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
    else:
        row = t2.rows[1]
        for idx, v in enumerate(['Baik', '100%', '12,5', '0.00']):
            _set_cell_margins(row.cells[idx], top=45, bottom=45, left=55, right=55)
            _set_cell_text(row.cells[idx], v, size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)

    tot_row = t2.rows[rows_n + 1]
    m_tot = tot_row.cells[0].merge(tot_row.cells[2])
    _set_cell_margins(m_tot, top=50, bottom=50, left=55, right=55)
    _set_cell_text(m_tot, 'Total AK Konversi', size=BODY_SIZE, bold=True)
    _set_cell_margins(tot_row.cells[3], top=50, bottom=50, left=55, right=55)
    _set_cell_text(tot_row.cells[3], format_decimal_id(total_ak), size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    _set_col_widths(t2, (3.8, 3.4, 4.8, 5.0))

    _add_para(doc, '', space_after=14)
    _add_para(doc, 'Ditetapkan di Sukabumi', size=BODY_SIZE, space_after=1)
    _add_para(doc, f'Pada tanggal {format_tanggal_id(tgl, pad_day=True)}', size=BODY_SIZE, space_after=1)
    _add_para(doc, WAREK_1_DEFAULT['jabatan'], size=BODY_SIZE, space_after=48)
    _add_para(doc, WAREK_1_DEFAULT['nama'], size=BODY_SIZE, underline=True, space_after=1)
    _add_para(doc, f'NUPTK: {WAREK_1_DEFAULT["nuptk"]}', size=BODY_SIZE, space_after=0)

    return f'AA_02_Konversi_AK_{_safe_filename(info["nama"])}.docx', _to_bytes(doc)


def generate_aa_akumulasi_ak_docx(pengajuan):
    """AA Dokumen 3: Akumulasi Angka Kredit Jabatan Fungsional Asisten Ahli (1 hal)."""
    info = _dosen_identity_dict(pengajuan)
    tgl = _safe_date(pengajuan.tanggal_akumulasi_ak)
    nomor = format_nomor_surat(pengajuan.nomor_pak_kumulatif, 'PAK-JAD/NPU', tgl)
    masa_penilaian = (pengajuan.masa_penilaian_ak or '-').strip()

    ak_konv = pengajuan.total_ak_konversi
    ak_pres = pengajuan.total_ak_prestasi
    ak_pend = pengajuan.ak_pendidikan_formal or Decimal('150.00')
    total_ak = pengajuan.total_ak_kumulatif
    ak_min = pengajuan.ak_minimal_jenjang or Decimal('150.00')
    kelebihan = pengajuan.kelebihan_ak
    kekurangan = pengajuan.kekurangan_ak

    doc = _new_letterhead_doc()
    _add_para(doc, 'AKUMULASI ANGKA KREDIT', size=TITLE_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=1)
    _add_para(doc, 'JABATAN FUNGSIONAL ASISTEN AHLI', size=TITLE_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=1)
    _add_para(doc, f'Nomor: {nomor}', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=6)

    # Baris Instansi & Masa Penilaian
    bar = doc.add_table(rows=1, cols=2)
    bar.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(bar, bordered=False)
    _set_cell_text(bar.rows[0].cells[0], 'INSTANSI : Universitas Nusa Putra', size=BODY_SIZE, bold=True)
    _set_cell_text(bar.rows[0].cells[1], f'MASA PENILAIAN : {masa_penilaian}', size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.RIGHT)
    _set_col_widths(bar, (7.4, 9.6))

    # Tabel I: Keterangan Perorangan
    unit_kerja = f'{info["prodi"]} Universitas Nusa Putra' if info['prodi'] != '-' else 'Universitas Nusa Putra'
    rows_i = [
        ('1', 'Nama', info['nama']),
        ('2', 'NUPTK', info['nuptk']),
        ('3', 'Tempat / Tanggal Lahir', info['ttl'].replace(', ', ' / ')),
        ('4', 'Jenis Kelamin', info['jenis_kelamin']),
        ('5', 'Pendidikan', info['pendidikan']),
        ('6', 'Jabatan / TMT', info['jabatan_tmt']),
        ('7', 'Golongan Ruang / TMT', info['pangkat_tmt']),
        ('8', 'Masa Kerja Jabatan', pengajuan.masa_kerja_jabatan or '0 Bulan 0 Tahun'),
        ('9', 'Unit Kerja', unit_kerja),
    ]
    t1 = doc.add_table(rows=len(rows_i) + 1, cols=3)
    t1.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(t1, bordered=True)
    _set_row_header(t1.rows[0])
    _set_cell_margins(t1.rows[0].cells[0], top=35, bottom=35, left=55, right=55)
    _set_cell_text(t1.rows[0].cells[0], 'I', size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    m_h = t1.rows[0].cells[1].merge(t1.rows[0].cells[2])
    _set_cell_margins(m_h, top=35, bottom=35, left=55, right=55)
    _set_cell_text(m_h, 'KETERANGAN PERORANGAN', size=BODY_SIZE, bold=True)
    for idx, (no, lbl, val) in enumerate(rows_i, start=1):
        row = t1.rows[idx]
        for c in row.cells:
            _set_cell_margins(c, top=28, bottom=28, left=55, right=55)
        _set_cell_text(row.cells[0], no, size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
        _set_cell_text(row.cells[1], lbl, size=BODY_SIZE)
        _set_cell_text(row.cells[2], val, size=BODY_SIZE)
    _set_col_widths(t1, (1.1, 6.2, 9.7))

    _add_para(doc, '', space_after=4)

    # Tabel II: Penetapan AK
    t2 = doc.add_table(rows=6, cols=6)
    t2.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(t2, bordered=True)
    _set_row_header(t2.rows[0])
    for idx, h in enumerate(['II', 'PENETAPAN AK', 'LAMA', 'BARU', 'JUMLAH', 'KETERANGAN']):
        _set_cell_margins(t2.rows[0].cells[idx], top=35, bottom=35, left=40, right=40)
        _set_cell_text(t2.rows[0].cells[idx], h, size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    for idx, num in enumerate(['1', '2', '3', '4', '5', '6']):
        _set_cell_margins(t2.rows[1].cells[idx], top=24, bottom=24, left=40, right=40)
        _set_cell_text(t2.rows[1].cells[idx], num, size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)

    ak_pend_str = str(int(ak_pend)) if ak_pend == int(ak_pend) else format_decimal_id(ak_pend)
    rows_ak = [
        ('1', 'AK Konversi', '', format_decimal_id(ak_konv), format_decimal_id(ak_konv), ''),
        ('2', 'AK Prestasi', '', format_decimal_id(ak_pres), format_decimal_id(ak_pres), ''),
        ('3', 'AK Pendidikan Formal', '', ak_pend_str, ak_pend_str, ''),
    ]
    for i, vals in enumerate(rows_ak, start=2):
        row = t2.rows[i]
        for idx, v in enumerate(vals):
            _set_cell_margins(row.cells[idx], top=30, bottom=30, left=40, right=40)
            al = WD_ALIGN_PARAGRAPH.LEFT if idx == 1 else WD_ALIGN_PARAGRAPH.CENTER
            _set_cell_text(row.cells[idx], v, size=BODY_SIZE, align=al)

    tot_r = t2.rows[5]
    m_t = tot_r.cells[0].merge(tot_r.cells[2])
    _set_cell_margins(m_t, top=35, bottom=35, left=40, right=40)
    _set_cell_text(m_t, 'TOTAL AK', size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    _set_cell_margins(tot_r.cells[3], top=35, bottom=35, left=40, right=40)
    _set_cell_text(tot_r.cells[3], format_decimal_id(total_ak), size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    _set_cell_margins(tot_r.cells[4], top=35, bottom=35, left=40, right=40)
    _set_cell_text(tot_r.cells[4], format_decimal_id(total_ak), size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    _set_cell_margins(tot_r.cells[5], top=35, bottom=35, left=40, right=40)
    _set_cell_text(tot_r.cells[5], '', size=BODY_SIZE)
    _set_col_widths(t2, (1.1, 5.5, 2.0, 2.2, 2.4, 3.8))

    _add_para(doc, '', space_after=4)

    # Tabel III: Ringkasan Minimal/Kelebihan & Rekomendasi
    ak_min_str = str(int(ak_min)) if ak_min == int(ak_min) else format_decimal_id(ak_min)
    t3 = doc.add_table(rows=5, cols=3)
    t3.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(t3, bordered=True)
    _set_row_header(t3.rows[0])
    for idx, h in enumerate(['KETERANGAN', 'Pangkat', 'Jenjang Jabatan']):
        _set_cell_margins(t3.rows[0].cells[idx], top=32, bottom=32, left=55, right=55)
        _set_cell_text(t3.rows[0].cells[idx], h, size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.LEFT if idx == 0 else WD_ALIGN_PARAGRAPH.CENTER)

    ringkasan_rows = [
        ('Angka Kredit minimal yang harus dipenuhi untuk kenaikan pangkat / jenjang', '-', ak_min_str),
        ('Kelebihan angka kredit yang dicapai untuk kenaikan pangkat / jenjang', '', format_decimal_id(kelebihan) if kelebihan > 0 else '-'),
        ('Kekurangan angka kredit yang dicapai untuk kenaikan pangkat / jenjang', '', format_decimal_id(kekurangan) if kekurangan > 0 else '-'),
    ]
    for i, (k, p_val, j_val) in enumerate(ringkasan_rows, start=1):
        row = t3.rows[i]
        for c in row.cells:
            _set_cell_margins(c, top=30, bottom=30, left=55, right=55)
        _set_cell_text(row.cells[0], k, size=BODY_SIZE)
        _set_cell_text(row.cells[1], p_val, size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
        _set_cell_text(row.cells[2], j_val, size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)

    # Baris III Rekomendasi
    rek_row = t3.rows[4]
    _set_cell_margins(rek_row.cells[0], top=35, bottom=35, left=55, right=55)
    _set_cell_text(rek_row.cells[0], 'III', size=BODY_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    m_rek = rek_row.cells[1].merge(rek_row.cells[2])
    _set_cell_margins(m_rek, top=35, bottom=35, left=55, right=55)
    p_rek = m_rek.paragraphs[0]
    p_rek.paragraph_format.space_before = Pt(0)
    p_rek.paragraph_format.space_after = Pt(0)
    p_rek.paragraph_format.line_spacing = 1.1
    for txt, bld in [
        ('Rekomendasi:\n', True),
        ('Dapat diangkat dalam jabatan akademik / fungsional sebagai ', False),
        ('Asisten Ahli 150', True),
        (', sesuai Sertifikat Uji Kompetensi Kenaikan Jabatan Akademik Dosen Terhitung Mulai Tanggal dalam bidang ilmu ', False),
        (f'{info["bidang_ilmu"]}.', True),
    ]:
        r = p_rek.add_run(txt)
        _set_font(r, size=BODY_SIZE, bold=bld)
    _set_col_widths(t3, (8.4, 3.8, 4.8))

    _add_para(doc, '', space_after=8)
    _add_signature_right(doc, [
        ('Ditetapkan di Sukabumi', False, False),
        (f'Pada tanggal {format_tanggal_id(tgl, pad_day=True)}', False, False),
        ('Rektor,', False, False),
        ('', False, False),
        ('', False, False),
        ('', False, False),
        (PIMPINAN_PT_DEFAULT['nama'], True, True),
    ], left_width=8.6, right_width=8.4, size=BODY_SIZE)

    _add_para(doc, 'Tembusan disampaikan kepada:', size=BODY_SIZE, space_before=6, space_after=1)
    for tmb in [
        '1.  Sekretaris Jenderal Kemendiktisaintek;',
        '2.  Direktur Jenderal Dikti Kemendiktisaintek;',
        '3.  Wakil Rektor Universitas Nusa Putra;',
        '4.  Ketua Program Studi.',
    ]:
        _add_para(doc, tmb, size=BODY_SIZE, space_after=1, line_spacing=1.1)

    return f'AA_03_Akumulasi_AK_{_safe_filename(info["nama"])}.docx', _to_bytes(doc)


def generate_aa_sk_rektor_docx(pengajuan):
    """AA Dokumen 4: SK Rektor Pengangkatan Pertama dalam Jabatan Akademik Dosen Asisten Ahli (2 hal)."""
    info = _dosen_identity_dict(pengajuan)
    tgl_sk = _safe_date(pengajuan.tanggal_sk_rektor)
    tgl_senat = pengajuan.tanggal_ba_senat or tgl_sk
    tgl_pak = pengajuan.tanggal_akumulasi_ak or tgl_sk
    tmt_aa = pengajuan.tmt_sk_aa or tgl_sk

    nomor_sk = format_nomor_surat(pengajuan.nomor_sk_rektor, 'SK/JF/NPU', tgl_sk, default_dots='......')
    nomor_senat = format_nomor_surat(pengajuan.nomor_ba_senat, 'BA-SENAT/NPU', tgl_senat, default_dots='...')
    nomor_pak = format_nomor_surat(pengajuan.nomor_pak_kumulatif, 'PAK-JAD/NPU', tgl_pak, default_dots='...')

    doc = _new_letterhead_doc()
    _add_para(doc, 'SURAT KEPUTUSAN', size=TITLE_SIZE, bold=True, underline=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=1)
    _add_para(doc, f'NOMOR: {nomor_sk}', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=8)
    _add_para(doc, 'TENTANG', size=TITLE_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=1)
    _add_para(doc, 'TENTANG PENGANGKATAN PERTAMA DALAM JABATAN AKADEMIK DOSEN', size=TITLE_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=1)
    _add_para(doc, 'UNIVERSITAS NUSA PUTRA', size=TITLE_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=8)
    _add_para(doc, 'Rektor Universitas Nusa Putra,', size=BODY_SIZE, space_after=4)

    def _add_sk_block(label, items_list):
        t = doc.add_table(rows=len(items_list), cols=4)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(t, bordered=False)
        for i, (poin, teks) in enumerate(items_list):
            row = t.rows[i]
            for c in row.cells:
                _set_cell_margins(c, top=14, bottom=14, left=18, right=18)
                c.vertical_alignment = WD_ALIGN_VERTICAL.TOP
            _set_cell_text(row.cells[0], label if i == 0 else '', size=BODY_SIZE)
            _set_cell_text(row.cells[1], ':' if i == 0 else '', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
            _set_cell_text(row.cells[2], poin, size=BODY_SIZE)
            _set_cell_text(row.cells[3], teks, size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
        _set_col_widths(t, (3.6, 0.4, 0.8, 12.2))

    _add_sk_block('Menimbang', [
        ('a.', f'bahwa {info["sapaan"]} {info["nama"]} merupakan Dosen Tetap Universitas Nusa Putra yang telah memenuhi persyaratan untuk diangkat pertama kali dalam Jabatan Akademik Dosen;'),
        ('b.', 'bahwa berdasarkan Penetapan Angka Kredit Kumulatif, hasil penilaian kinerja, dan hasil uji kompetensi Jabatan Akademik Dosen yang tercatat dalam Sistem Informasi Sumber Daya Terintegrasi, yang bersangkutan dinyatakan memenuhi persyaratan untuk diangkat dalam Jabatan Akademik Dosen Asisten Ahli;'),
        ('c.', 'bahwa Universitas Nusa Putra memiliki peringkat Akreditasi Unggul sehingga Rektor Universitas Nusa Putra memiliki kewenangan menetapkan pengangkatan pertama dalam Jabatan Akademik Dosen Asisten Ahli sesuai dengan ketentuan peraturan perundang-undangan;'),
        ('d.', 'bahwa berdasarkan pertimbangan sebagaimana dimaksud dalam huruf a, huruf b, dan huruf c, perlu menetapkan Keputusan Rektor Universitas Nusa Putra tentang Pengangkatan Pertama dalam Jabatan Akademik Dosen Asisten Ahli.'),
    ])
    _add_para(doc, '', space_after=4)
    _add_sk_block('Mengingat', [
        ('1.', 'Undang-Undang Nomor 14 Tahun 2005 tentang Guru dan Dosen;'),
        ('2.', 'Undang-Undang Nomor 12 Tahun 2012 tentang Pendidikan Tinggi;'),
        ('3.', 'Peraturan Pemerintah Nomor 37 Tahun 2009 tentang Dosen;'),
        ('4.', 'Peraturan Pemerintah Nomor 4 Tahun 2014 tentang Penyelenggaraan Pendidikan Tinggi dan Pengelolaan Perguruan Tinggi;'),
        ('5.', 'Peraturan Menteri Pendidikan Tinggi, Sains, dan Teknologi Nomor 52 Tahun 2025 tentang Profesi, Karier, dan Penghasilan Dosen;'),
        ('6.', 'Keputusan Menteri Pendidikan Tinggi, Sains, dan Teknologi Nomor 39/M/KEP/2026 tentang Petunjuk Teknis Layanan Pengembangan Profesi dan Karier Dosen;'),
        ('7.', 'Statuta Universitas Nusa Putra.'),
    ])
    _add_para(doc, '', space_after=4)
    _add_sk_block('Memperhatikan', [
        ('a.', 'Keputusan Badan Akreditasi Nasional Perguruan Tinggi Nomor 2659/SK/BAN-PT/Ak/PT/IX/2025 tentang Peringkat Akreditasi Universitas Nusa Putra;'),
        ('b.', f'Berita Acara Senat Universitas Nusa Putra Nomor {nomor_senat} tanggal {format_tanggal_id(tgl_senat)};'),
        ('c.', f'Penetapan Angka Kredit Kumulatif Pengangkatan Pertama dalam Jabatan Akademik Dosen Asisten Ahli Nomor {nomor_pak} tanggal {format_tanggal_id(tgl_pak)};'),
        ('d.', 'hasil penilaian kinerja dosen selama masa penilaian dengan predikat paling rendah baik;'),
        ('e.', f'hasil uji kompetensi Jabatan Akademik Dosen atas nama {info["nama"]} dalam bidang ilmu {info["bidang_ilmu"]} yang tercatat dalam Sistem Informasi Sumber Daya Terintegrasi.'),
    ])

    # Halaman lanjutan tanpa kop: MEMUTUSKAN & Tanda Tangan Rektor
    _add_plain_next_page_section(doc)
    _add_para(doc, 'MEMUTUSKAN', size=TITLE_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=6)

    def _add_diktum(label, text, bold=False):
        t = doc.add_table(rows=1, cols=3)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(t, bordered=False)
        for c in t.rows[0].cells:
            _set_cell_margins(c, top=22, bottom=22, left=20, right=20)
            c.vertical_alignment = WD_ALIGN_VERTICAL.TOP
        _set_cell_text(t.rows[0].cells[0], label, size=BODY_SIZE)
        _set_cell_text(t.rows[0].cells[1], ':', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
        _set_cell_text(t.rows[0].cells[2], text, size=BODY_SIZE, bold=bold, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
        _set_col_widths(t, (3.2, 0.4, 13.4))

    _add_diktum('Menetapkan', 'KEPUTUSAN REKTOR UNIVERSITAS NUSA PUTRA TENTANG PENGANGKATAN PERTAMA DALAM JABATAN AKADEMIK DOSEN ASISTEN AHLI.')

    # Diktum Kesatu dengan tabel biodata
    t_k1 = doc.add_table(rows=12, cols=4)
    t_k1.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(t_k1, bordered=False)
    for row in t_k1.rows:
        for c in row.cells:
            _set_cell_margins(c, top=16, bottom=16, left=18, right=18)
            c.vertical_alignment = WD_ALIGN_VERTICAL.TOP
    _set_cell_text(t_k1.rows[0].cells[0], 'Kesatu', size=BODY_SIZE)
    _set_cell_text(t_k1.rows[0].cells[1], ':', size=BODY_SIZE, align=WD_ALIGN_PARAGRAPH.CENTER)
    m_k1_head = t_k1.rows[0].cells[2].merge(t_k1.rows[0].cells[3])
    _set_cell_text(m_k1_head, f'Terhitung mulai tanggal {format_tanggal_id(tmt_aa, pad_day=True)}, mengangkat untuk pertama kali:', size=BODY_SIZE)

    fakultas_label = info['fakultas']
    if fakultas_label != '-' and not fakultas_label.lower().startswith('fakultas'):
        fakultas_label = f'Fakultas {fakultas_label}'

    bio_rows = [
        ('Nama', info['nama']),
        ('NUPTK', info['nuptk']),
        ('Tempat, tanggal lahir', info['ttl']),
        ('Pendidikan tertinggi', info['pendidikan_sk']),
        ('Status kepegawaian', 'Dosen Tetap'),
        ('Program Studi', info['prodi']),
        ('Fakultas', fakultas_label),
        ('Unit kerja', 'Universitas Nusa Putra'),
        ('Bidang ilmu atau kepakaran', info['bidang_ilmu']),
    ]
    for i, (lbl, val) in enumerate(bio_rows, start=1):
        _set_cell_text(t_k1.rows[i].cells[2], lbl, size=BODY_SIZE)
        _set_cell_text(t_k1.rows[i].cells[3], val, size=BODY_SIZE)

    m_k1_tail = t_k1.rows[11].cells[2].merge(t_k1.rows[11].cells[3])
    _set_cell_text(m_k1_tail, 'dalam Jabatan Akademik Dosen Asisten Ahli dengan angka kredit 150.', size=BODY_SIZE)
    _set_col_widths(t_k1, (3.2, 0.4, 5.4, 8.0))

    _add_diktum('Kedua', 'Dosen sebagaimana dimaksud dalam Diktum KESATU wajib melaksanakan pendidikan, penelitian, pengabdian kepada masyarakat, dan kegiatan penunjang akademik sesuai dengan beban kerja dosen, standar kinerja, kode etik, serta ketentuan yang berlaku di Universitas Nusa Putra.')
    _add_diktum('Ketiga', 'Pengangkatan dalam Jabatan Akademik Dosen sebagaimana dimaksud dalam Diktum KESATU tidak dengan sendirinya menimbulkan hak atas tunjangan profesi, tunjangan jabatan, atau hak keuangan lainnya.\nPemberian hak keuangan dilaksanakan setelah yang bersangkutan memenuhi seluruh persyaratan dan sesuai dengan ketentuan peraturan perundang-undangan, peraturan kepegawaian Universitas Nusa Putra, dan kemampuan keuangan Universitas Nusa Putra.')
    _add_diktum('Keempat', 'Apabila di kemudian hari ditemukan kekeliruan, ketidaksesuaian data, dokumen yang tidak sah, atau tidak terpenuhinya persyaratan yang menjadi dasar penerbitan keputusan ini, akan dilakukan perbaikan, peninjauan kembali, pembatalan, atau pencabutan sesuai dengan ketentuan peraturan perundang-undangan.')
    _add_diktum('Kelima', 'Keputusan ini mulai berlaku pada tanggal ditetapkan.')

    _add_para(doc, '', space_after=14)
    _add_signature_right(doc, [
        ('Ditetapkan di : Sukabumi', False, False),
        (f'Pada tanggal : {format_tanggal_id(tgl_sk, pad_day=True)}', False, False),
        ('Rektor,', False, False),
        ('', False, False),
        ('', False, False),
        ('', False, False),
        (PIMPINAN_PT_DEFAULT['nama_sk'], True, True),
        (f'NIDN. {PIMPINAN_PT_DEFAULT["nidn"]}', False, False),
    ], left_width=8.6, right_width=8.4, size=BODY_SIZE)

    _add_para(doc, 'Tembusan:', size=BODY_SIZE, space_before=6, space_after=1)
    for tmb in [
        '1.  Sekretaris Jenderal Kemendiktisaintek;',
        '2.  Direktur Jenderal Dikti Kemendiktisaintek;',
        '3.  Wakil Rektor Universitas Nusa Putra;',
        '4.  Ketua Program Studi.',
    ]:
        _add_para(doc, tmb, size=BODY_SIZE, space_after=1, line_spacing=1.1)

    return f'AA_04_SK_Rektor_Asisten_Ahli_{_safe_filename(info["nama"])}.docx', _to_bytes(doc)


# ==========================================
# DISPATCHER & BUNDLE ZIP
# ==========================================

GENERATOR_MAP = {
    'BA_KOMITE': generate_ba_komite_docx,
    'PAKTA_KEABSAHAN': generate_pakta_keabsahan_docx,
    'PAKTA_VALIDASI': generate_pakta_validasi_docx,
    'BA_SENAT': generate_ba_senat_docx,
    'SURAT_PENGANTAR': generate_surat_pengantar_docx,
    'PERNYATAAN_PIMPINAN': generate_pernyataan_pimpinan_docx,
    'AA_PAK_PRESTASI': generate_aa_pak_prestasi_docx,
    'AA_KONVERSI_AK': generate_aa_konversi_ak_docx,
    'AA_AKUMULASI_AK': generate_aa_akumulasi_ak_docx,
    'AA_SK_REKTOR': generate_aa_sk_rektor_docx,
}

LEKTOR_DOC_CODES = (
    'BA_KOMITE',
    'PAKTA_KEABSAHAN',
    'PAKTA_VALIDASI',
    'BA_SENAT',
    'SURAT_PENGANTAR',
    'PERNYATAAN_PIMPINAN',
)

AA_DOC_CODES = (
    'AA_PAK_PRESTASI',
    'AA_KONVERSI_AK',
    'AA_AKUMULASI_AK',
    'AA_SK_REKTOR',
)


def generate_jad_document_bytes(pengajuan, jenis_dokumen):
    fn = GENERATOR_MAP.get(jenis_dokumen)
    if fn is None:
        raise ValueError(f'Jenis dokumen JAD tidak dikenal: {jenis_dokumen}')
    return fn(pengajuan)


def generate_jad_bundle_zip(pengajuan, jenis_codes):
    buf = io.BytesIO()
    files_generated = []
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        for code in jenis_codes:
            filename, data = generate_jad_document_bytes(pengajuan, code)
            zf.writestr(filename, data)
            files_generated.append((code, filename, data))
    prefix = 'Paket_Berkas_AA' if pengajuan.jalur == 'ASISTEN_AHLI' else 'Paket_Berkas_JAD'
    zip_name = f'{prefix}_{_safe_filename(pengajuan.dosen.nama_lengkap)}.zip'
    return zip_name, buf.getvalue(), files_generated
