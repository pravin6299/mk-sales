from django.conf import settings
from django.http import Http404
from django.contrib.auth import login
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render

from .models import User
from .oidc import start as start_oidc


class SignupForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User


def signup(request):
    if not settings.DEBUG:
        raise Http404
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = SignupForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        login(request, form.save())
        return redirect("workspace_create")
    return render(request, "form.html", {
        "title": "Create an account", "submit": "Sign up", "form": form, "signup": True,
    })


def sign_in(request):
    if settings.DEBUG:
        return LoginView.as_view()(request)
    return start_oidc(request)
