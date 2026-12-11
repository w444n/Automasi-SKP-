import os

import cloudinary.utils
import requests
from cloudinary_storage.storage import RawMediaCloudinaryStorage
from django.core.files.base import ContentFile


class SafeRawMediaCloudinaryStorage(RawMediaCloudinaryStorage):
    """
    Wrapper aman untuk RawMediaCloudinaryStorage.
    Cloudinary secara bawaan sering memblokir pengiriman publik file PDF/ZIP (HTTP 401/403).
    Bila URL publik ditolak atau 404, storage ini otomatis mengambil file melalui
    Cloudinary Signed Private Download API menggunakan API_KEY & API_SECRET.
    """

    REQUEST_TIMEOUT = 20

    def _open(self, name, mode='rb'):
        norm_name = self._normalise_name(name)
        public_id = self._prepend_prefix(norm_name)
        rtype = self._get_resource_type(norm_name)

        # 1. Coba URL standar terlebih dahulu (paling cepat untuk file non-PDF)
        public_url = self._get_url(norm_name)
        try:
            response = requests.get(public_url, timeout=self.REQUEST_TIMEOUT)
        except requests.RequestException:
            response = None

        if response is not None and response.status_code == 200:
            return self._build_content_file(response.content, norm_name, mode)

        # 2. Fallback: Signed API download URL (membypass blokir PDF/ZIP publik Cloudinary)
        fallback_urls = []
        try:
            fallback_urls.append(
                cloudinary.utils.private_download_url(
                    public_id,
                    '',
                    resource_type=rtype,
                    type='upload',
                    attachment=False,
                )
            )
        except Exception:
            pass

        try:
            signed_cdn_url, _ = cloudinary.utils.cloudinary_url(
                public_id,
                resource_type=rtype,
                type='upload',
                sign_url=True,
                secure=True,
            )
            if signed_cdn_url:
                fallback_urls.append(signed_cdn_url)
        except Exception:
            pass

        stem, ext = os.path.splitext(public_id)
        ext_clean = ext.lstrip('.').lower()
        if ext_clean:
            try:
                fallback_urls.append(
                    cloudinary.utils.private_download_url(
                        stem,
                        ext_clean,
                        resource_type='image',
                        type='upload',
                        attachment=False,
                    )
                )
            except Exception:
                pass

        for url in fallback_urls:
            try:
                resp = requests.get(url, timeout=self.REQUEST_TIMEOUT)
                if resp.status_code == 200:
                    return self._build_content_file(resp.content, norm_name, mode)
            except requests.RequestException:
                continue

        status_info = response.status_code if response is not None else 'network_error'
        raise FileNotFoundError(f'Gagal mengunduh file dari Cloudinary ({status_info}): {norm_name}')

    @staticmethod
    def _build_content_file(raw_bytes, name, mode):
        file_obj = ContentFile(raw_bytes)
        file_obj.name = name
        file_obj.mode = mode
        return file_obj
