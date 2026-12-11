from .models import Notifikasi

IMPERSONATE_SESSION_KEY = '_skp_impersonate'


def notifikasi_context(request):
    """
    Menyediakan daftar notifikasi terbaru, jumlah belum dibaca, serta status mode
    Login As (impersonate) secara ringan untuk navbar Dosen maupun Admin (0 query bila belum login).
    """
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated:
        return {
            'notif_unread_count': 0,
            'notif_recent_list': [],
            'is_admin_notif_ctx': False,
            'is_impersonating': False,
            'impersonate_info': None,
        }

    is_admin_ctx = request.path.startswith('/admin/')
    impersonate_info = None
    if not is_admin_ctx:
        raw_imp = request.session.get(IMPERSONATE_SESSION_KEY)
        if isinstance(raw_imp, dict) and raw_imp.get('dosen_id'):
            impersonate_info = raw_imp

    recent = list(
        Notifikasi.objects.filter(penerima_id=user.id)
        .only('id', 'kategori', 'judul', 'pesan', 'tautan', 'sudah_dibaca', 'dibuat_pada')
        .order_by('-dibuat_pada', '-id')[:12]
    )
    unread_in_recent = sum(1 for n in recent if not n.sudah_dibaca)
    if len(recent) < 12:
        unread_count = unread_in_recent
    else:
        unread_count = Notifikasi.objects.filter(penerima_id=user.id, sudah_dibaca=False).count()

    return {
        'notif_unread_count': unread_count,
        'notif_recent_list': recent,
        'is_admin_notif_ctx': is_admin_ctx,
        'is_impersonating': bool(impersonate_info),
        'impersonate_info': impersonate_info,
    }
