from django.contrib.auth.backends import ModelBackend
from django.contrib.auth import get_user_model

class EmailBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        UserModel = get_user_model()
        try:
            # Check if username is actually an email
            user = UserModel.objects.filter(email=username).first()
            if not user:
                # Fallback to standard username
                user = UserModel.objects.filter(username=username).first()
            
            if user and user.check_password(password):
                return user
        except Exception:
            return None
        return None
