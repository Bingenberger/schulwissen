"""Anmelden, Abmelden, Passwort vergessen/neu/ändern und „Mein Konto“.

Die Ansichten sind dünne Hüllen um die Django-Ansichten: eigene Vorlagen,
Texte in Du-Form und ein Hinweis, ob die Anmeldung mit Nextcloud bereitsteht.
"""

from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import forms as auth_forms
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse_lazy

from kern import konfig, oidc
from verwaltung.formulare import NameFormular

PASSWORT_REGELN = (
    "Mindestens 10 Zeichen, nicht nur Ziffern und nicht zu leicht zu erraten – "
    "zum Beispiel zwei Wörter mit einer Zahl dazwischen."
)


class AnmeldeFormular(auth_forms.AuthenticationForm):
    error_messages = {
        "invalid_login": (
            "Das hat nicht geklappt. Prüf bitte deine E-Mail-Adresse und dein Passwort "
            "(Groß- und Kleinschreibung zählt)."
        ),
        "inactive": "Dieses Konto ist ausgeschaltet. Wende dich bitte an die Betreuung.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "E-Mail-Adresse"
        self.fields["username"].widget.attrs.update(
            {"autocomplete": "username", "inputmode": "email", "autocapitalize": "none"}
        )
        self.fields["password"].label = "Passwort"


class _NeuesPasswortMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["new_password1"].label = "Neues Passwort"
        self.fields["new_password1"].help_text = PASSWORT_REGELN
        self.fields["new_password2"].label = "Neues Passwort noch einmal"
        self.fields["new_password2"].help_text = ""
        self.error_messages = {
            **self.error_messages,
            "password_mismatch": "Die beiden Passwörter sind nicht gleich.",
        }


class NeuesPasswortFormular(_NeuesPasswortMixin, auth_forms.SetPasswordForm):
    pass


class PasswortAendernFormular(_NeuesPasswortMixin, auth_forms.PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["old_password"].label = "Bisheriges Passwort"
        self.error_messages = {
            **self.error_messages,
            "password_incorrect": "Das bisherige Passwort stimmt nicht.",
        }


class PasswortVergessenFormular(auth_forms.PasswordResetForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].label = "E-Mail-Adresse"


class Anmelden(auth_views.LoginView):
    template_name = "anmeldung/anmelden.html"
    authentication_form = AnmeldeFormular
    redirect_authenticated_user = True

    def get_context_data(self, **kwargs):
        kontext = super().get_context_data(**kwargs)
        kontext["nextcloud"] = konfig.oidc() is not None
        # Nach einer gescheiterten Nextcloud-Anmeldung die Passwortanmeldung aufklappen.
        kontext["passwort_auf"] = self.request.session.pop(oidc.SITZUNG_PASSWORT_AUF, False)
        return kontext


class Abmelden(auth_views.LogoutView):
    """Nur per POST (Django 5); das Personenmenü schickt ein Formular."""

    def post(self, request, *args, **kwargs):
        antwort = super().post(request, *args, **kwargs)
        messages.info(request, "Du bist abgemeldet. Bis bald!")
        return antwort


class PasswortVergessen(auth_views.PasswordResetView):
    template_name = "anmeldung/passwort_vergessen.html"
    form_class = PasswortVergessenFormular
    email_template_name = "anmeldung/mail_passwort.txt"
    subject_template_name = "anmeldung/mail_passwort_betreff.txt"
    success_url = reverse_lazy("kern:passwort_gesendet")

    @property
    def extra_email_context(self):
        # Die öffentliche Adresse statt des Hosts der Anfrage: hinter dem
        # Proxy wäre der Link sonst womöglich falsch.
        return {"adresse": settings.OEFFENTLICHE_URL}


class PasswortGesendet(auth_views.PasswordResetDoneView):
    template_name = "anmeldung/passwort_vergessen.html"
    extra_context = {"gesendet": True}


class PasswortNeu(auth_views.PasswordResetConfirmView):
    template_name = "anmeldung/passwort_neu.html"
    form_class = NeuesPasswortFormular
    success_url = reverse_lazy("kern:passwort_fertig")


class PasswortFertig(auth_views.PasswordResetCompleteView):
    template_name = "anmeldung/passwort_neu.html"
    extra_context = {"fertig": True}


class PasswortAendern(auth_views.PasswordChangeView):
    template_name = "anmeldung/passwort_aendern.html"
    form_class = PasswortAendernFormular
    success_url = reverse_lazy("kern:konto")

    def form_valid(self, form):
        antwort = super().form_valid(form)
        messages.success(self.request, "Dein neues Passwort ist gespeichert.")
        return antwort


@login_required
def konto(request):
    if request.method == "POST":
        formular = NameFormular(request.POST)
        if formular.is_valid():
            # Nur der eigene Name: pk, E-Mail & Co. aus der Anfrage zählen nicht.
            request.user.anzeigename = formular.cleaned_data["anzeigename"]
            request.user.save(update_fields=["anzeigename"])
            messages.success(request, "Dein Name ist gespeichert.")
            return redirect("kern:konto")
    else:
        formular = NameFormular(initial={"anzeigename": request.user.anzeigename})
    zugang = konfig.oidc()
    verbunden = bool(
        zugang and request.user.oidc_identitaeten.filter(issuer=zugang.issuer).exists()
    )
    return render(
        request,
        "anmeldung/konto.html",
        {"nextcloud": zugang is not None, "nextcloud_verbunden": verbunden, "formular": formular},
    )
