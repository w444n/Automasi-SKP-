from django.conf import settings
from django.contrib.sessions.middleware import SessionMiddleware
from django.contrib.sessions.backends.base import UpdateError
from django.contrib.sessions.exceptions import SessionInterrupted
from django.utils.cache import patch_vary_headers


ADMIN_SESSION_COOKIE_NAME = 'skp_admin_sessionid'


class SeparateAdminSessionMiddleware(SessionMiddleware):
    """
    Memisahkan cookie sesi Django Admin (/admin/) dari cookie sesi portal user
    agar admin dan dosen dapat login bersamaan di browser yang sama tanpa
    saling menimpa sesi.
    """

    @staticmethod
    def _cookie_name_for_request(request):
        if request.path.startswith('/admin'):
            return ADMIN_SESSION_COOKIE_NAME
        return settings.SESSION_COOKIE_NAME

    def process_request(self, request):
        cookie_name = self._cookie_name_for_request(request)
        session_key = request.COOKIES.get(cookie_name)
        request.session = self.SessionStore(session_key)

    def process_response(self, request, response):
        try:
            accessed = request.session.accessed
            modified = request.session.modified
            empty = request.session.is_empty()
        except AttributeError:
            return response

        cookie_name = self._cookie_name_for_request(request)

        if cookie_name in request.COOKIES and empty:
            response.delete_cookie(
                cookie_name,
                path=settings.SESSION_COOKIE_PATH,
                domain=settings.SESSION_COOKIE_DOMAIN,
                samesite=settings.SESSION_COOKIE_SAMESITE,
            )
            need_vary_cookie = True
        else:
            need_vary_cookie = accessed
            if (modified or settings.SESSION_SAVE_EVERY_REQUEST) and not empty:
                if request.session.get_expire_at_browser_close():
                    max_age = None
                    expires = None
                else:
                    max_age = request.session.get_expiry_age()
                    expires = None if max_age is None else self._http_date(max_age)
                if response.status_code < 500:
                    try:
                        request.session.save()
                    except UpdateError:
                        raise SessionInterrupted(
                            "The request's session was deleted before the "
                            "request completed. The user may have logged "
                            "out in a concurrent request, for example."
                        )
                    response.set_cookie(
                        cookie_name,
                        request.session.session_key,
                        max_age=max_age,
                        expires=expires,
                        domain=settings.SESSION_COOKIE_DOMAIN,
                        path=settings.SESSION_COOKIE_PATH,
                        secure=settings.SESSION_COOKIE_SECURE or None,
                        httponly=settings.SESSION_COOKIE_HTTPONLY or None,
                        samesite=settings.SESSION_COOKIE_SAMESITE,
                    )
                    need_vary_cookie = True

        if need_vary_cookie:
            patch_vary_headers(response, ('Cookie',))
        return response

    @staticmethod
    def _http_date(max_age):
        import time
        from django.utils.http import http_date

        return http_date(time.time() + max_age)


class NoCacheAuthenticatedMiddleware:
    """
    Mencegah browser menyimpan halaman terautentikasi pada HTTP cache / bfcache
    sehingga tombol Back setelah logout wajib memuat ulang dari server dan
    diarahkan kembali ke halaman login.
    """

    PUBLIC_ASSET_PREFIXES = ('/static/', '/media/', '/assets/', '/favicon.ico')
    PROTECTED_PREFIXES = (
        '/admin',
        '/dashboard',
        '/pembuatan-dokumen',
        '/jad',
        '/periode',
        '/kegiatan',
        '/rekap',
        '/generate',
        '/profil',
        '/riwayat',
        '/unduh',
        '/ganti-password',
        '/notifikasi',
        '/leave-impersonate',
        '/logout',
        '/login',
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        path = request.path or ''
        if path.startswith(self.PUBLIC_ASSET_PREFIXES):
            return response

        existing_cc = response.get('Cache-Control', '')
        if 'immutable' in existing_cc:
            return response

        is_auth = getattr(getattr(request, 'user', None), 'is_authenticated', False)
        if is_auth or path == '/' or path.startswith(self.PROTECTED_PREFIXES):
            response['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0, private'
            response['Pragma'] = 'no-cache'
            response['Expires'] = '0'
        return response
