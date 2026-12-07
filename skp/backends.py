from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend

UserModel = get_user_model()


class SKPModelBackend(ModelBackend):
    """
    Backend autentikasi SKP yang memuat relasi OneToOne data_dosen sekaligus
    dalam 1 query JOIN agar setiap request portal dosen tidak memicu query tambahan.
    """

    def get_user(self, user_id):
        try:
            user = (
                UserModel._default_manager.select_related('data_dosen')
                .get(pk=user_id)
            )
        except UserModel.DoesNotExist:
            return None
        return user if self.user_can_authenticate(user) else None
