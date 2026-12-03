from rest_framework.authentication import SessionAuthentication


class WorkspaceSessionAuthentication(SessionAuthentication):
    def authenticate_header(self, request):
        return "Session"
