# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import re

from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group as AuthGroup
from django.contrib.auth.forms import PasswordChangeForm, SetPasswordForm
from django.contrib.auth.password_validation import validate_password
from django.utils.translation import gettext_lazy as _

from devices.models import Device, Group
from library.models import DisplayProfile, Media
from notifications.models import MailSettings
from playlists.models import Playlist, Schedule

from .access import ADMIN_GROUP, OPERATOR_GROUP

ROTATIONS = [(0, "0°"), (90, "90°"), (180, "180°"), (270, "270°")]
DAYS = [("0", _("pn")), ("1", _("wt")), ("2", _("śr")), ("3", _("czw")), ("4", _("pt")), ("5", _("sb")),
        ("6", _("nd"))]


class StyledMixin:
    """Dokłada klasę .input do pól tekstowych i list (wygląd z projektu)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, (forms.CheckboxSelectMultiple, forms.RadioSelect, forms.CheckboxInput)):
                continue
            widget.attrs.setdefault("class", "input")


TIME_TEXT = re.compile(r"^(\d{1,2})(?:[:., h](\d{1,2})|(\d{2}))?$")


def normalize_time_text(value):
    """„7”, „730”, „7.30”, „07:30” → „07:30”; tekst, którego nie da się odczytać, zostaje bez zmian."""
    text = (value or "").strip()
    match = TIME_TEXT.match(text)
    if not match:
        return text
    hour, minute = int(match.group(1)), int(match.group(2) or match.group(3) or 0)
    if hour > 23 or minute > 59:
        return text
    return f"{hour:02d}:{minute:02d}"


class TimePickInput(forms.TimeInput):
    """Godzina jako pole tekstowe z listą co 15 min (panel.js, [data-timepick]); wpis „730” rozumiany jako 07:30."""

    input_type = "text"

    def __init__(self, attrs=None):
        base = {"data-timepick": "", "inputmode": "numeric", "autocomplete": "off", "placeholder": _("gg:mm"),
                "maxlength": "5", "class": "input timepick"}
        super().__init__({**base, **(attrs or {})}, format="%H:%M")

    def value_from_datadict(self, data, files, name):
        return normalize_time_text(super().value_from_datadict(data, files, name))


class GroupChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return str(obj)


class GroupMultipleField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, obj):
        return str(obj)


class EnrollForm(StyledMixin, forms.Form):
    name = forms.CharField(label=_("Nazwa urządzenia"), max_length=100,
                           help_text=_("Tak ekran będzie widoczny w panelu."))
    group = GroupChoiceField(label=_("Grupa"), queryset=Group.objects.all(), required=False,
                             empty_label=_("(bez grupy)"), help_text=_("Ekran od razu dostanie treści tej grupy."))
    ttl_days = forms.TypedChoiceField(label=_("Ważność pliku"), coerce=int,
                                      choices=[(7, _("7 dni")), (1, _("1 dzień")), (30, _("30 dni"))], initial=7)
    rotation = forms.TypedChoiceField(label=_("Obrót obrazu"), coerce=int, choices=ROTATIONS, initial=0,
                                      widget=forms.RadioSelect)


class BulkEnrollForm(forms.Form):
    csv_file = forms.FileField(label=_("Plik CSV"))


class DeviceSettingsForm(StyledMixin, forms.ModelForm):
    groups = GroupMultipleField(label=_("Grupy"), queryset=Group.objects.all(), required=False,
                                widget=forms.CheckboxSelectMultiple)
    rotation = forms.TypedChoiceField(label=_("Obrót obrazu"), coerce=int, choices=ROTATIONS,
                                      widget=forms.RadioSelect)

    class Meta:
        model = Device
        fields = ["name", "groups", "rotation", "profile"]
        labels = {"name": _("Nazwa"), "profile": _("Profil wyświetlania")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        default = DisplayProfile.default()
        self.fields["profile"].empty_label = (_("Domyślny (%(name)s)") % {"name": default.name} if default
                                              else _("Oryginalne pliki"))


class GroupForm(StyledMixin, forms.ModelForm):
    parent = GroupChoiceField(label=_("Grupa nadrzędna"), queryset=Group.objects.all(), required=False,
                              empty_label=_("(najwyższy poziom)"))

    class Meta:
        model = Group
        fields = ["name", "parent"]
        labels = {"name": _("Nazwa")}

    def clean_parent(self):
        parent = self.cleaned_data.get("parent")
        if parent and self.instance.pk and self.instance.pk in {g.pk for g in parent.lineage()}:
            raise forms.ValidationError(_("Grupa nie może być swoim własnym przodkiem."))
        return parent


class AssignDevicesForm(forms.Form):
    devices = forms.ModelMultipleChoiceField(label=_("Ekrany"), queryset=Device.objects.none(),
                                             widget=forms.SelectMultiple(attrs={"class": "input"}))

    def __init__(self, *args, group=None, **kwargs):
        super().__init__(*args, **kwargs)
        qs = Device.objects.exclude(status=Device.Status.BLOCKED)
        if group is not None:
            qs = qs.exclude(groups=group)
        self.fields["devices"].queryset = qs.order_by("name")


class MediaEditForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Media
        fields = ["name", "folder", "tags", "valid_from", "valid_to"]
        labels = {"name": _("Nazwa"), "folder": _("Folder"), "tags": _("Tagi"), "valid_from": _("Ważne od"),
                  "valid_to": _("Ważne do")}
        widgets = {"valid_from": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                   "valid_to": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}


class PlaylistForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = Playlist
        fields = ["name", "description"]
        labels = {"name": _("Nazwa"), "description": _("Opis")}
        widgets = {"description": forms.Textarea(attrs={"rows": 2})}


class ScheduleForm(StyledMixin, forms.ModelForm):
    target_type = forms.ChoiceField(label=_("Dla"),
                                    choices=[("group", _("Grupy")), ("device", _("Jednego urządzenia"))],
                                    widget=forms.RadioSelect, initial="group")
    group = GroupChoiceField(label=_("Grupa"), queryset=Group.objects.all(), required=False, empty_label="—")
    days_list = forms.MultipleChoiceField(label=_("Dni"), choices=DAYS, widget=forms.CheckboxSelectMultiple,
                                          initial=[code for code, _label in DAYS])

    class Meta:
        model = Schedule
        fields = ["playlist", "group", "device", "start_time", "end_time", "date_from", "date_to", "priority", "enabled"]
        labels = {"playlist": _("Playlista"), "device": _("Urządzenie"), "start_time": _("Od godziny"),
                  "end_time": _("Do godziny"), "date_from": _("Od dnia"), "date_to": _("Do dnia"),
                  "priority": _("Priorytet"), "enabled": _("Aktywny")}
        widgets = {
            "start_time": TimePickInput(),
            "end_time": TimePickInput(),
            "date_from": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "date_to": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, scope=None, **kwargs):
        super().__init__(*args, **kwargs)
        devices = Device.objects.exclude(status=Device.Status.BLOCKED).order_by("name")
        if scope is not None and scope.restricted:
            devices = scope.devices(devices)
            self.fields["group"].queryset = scope.groups()
        self.fields["device"].queryset = devices
        self.fields["device"].required = False
        self.fields["playlist"].queryset = Playlist.objects.order_by("name")
        if self.instance.pk:
            self.initial["days_list"] = list(self.instance.days)
            self.initial["target_type"] = "device" if self.instance.device_id else "group"

    def clean(self):
        cleaned = super().clean()
        target = cleaned.get("target_type")
        if target == "group":
            cleaned["device"] = None
            if not cleaned.get("group"):
                self.add_error("group", _("Wybierz grupę."))
        else:
            cleaned["group"] = None
            if not cleaned.get("device"):
                self.add_error("device", _("Wybierz urządzenie."))
        days = cleaned.get("days_list") or []
        if not days:
            self.add_error("days_list", _("Wybierz co najmniej jeden dzień."))
        if (cleaned.get("start_time") is None) != (cleaned.get("end_time") is None):
            self.add_error("end_time", _("Podaj obie godziny albo żadnej (cały dzień)."))
        if cleaned.get("date_from") and cleaned.get("date_to") and cleaned["date_from"] > cleaned["date_to"]:
            self.add_error("date_to", _("Data końcowa jest wcześniejsza niż początkowa."))
        return cleaned

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.days = "".join(sorted(self.cleaned_data["days_list"]))
        obj.group = self.cleaned_data.get("group")
        obj.device = self.cleaned_data.get("device")
        if commit:
            obj.save()
        return obj


class ScopeFieldsForm(forms.Form):
    """Pola „Ogranicz do grup”; grupy na liście po kolei według ścieżki (Cała firma / Budynek A / …)."""

    limit = forms.BooleanField(label=_("Ogranicz do grup"), required=False,
                               help_text=_("Widzi i zmienia tylko ekrany wybranych grup (razem z podgrupami)."))
    scope_groups = GroupMultipleField(label=_("Grupy"), queryset=Group.objects.all(), required=False,
                                      widget=forms.CheckboxSelectMultiple)

    def __init__(self, *args, groups=None, **kwargs):
        super().__init__(*args, **kwargs)
        groups = Group.objects.select_related("parent") if groups is None else groups
        self.fields["scope_groups"].choices = sorted(((g.pk, str(g)) for g in groups), key=lambda c: c[1].lower())

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("limit") and not cleaned.get("scope_groups"):
            self.add_error("scope_groups", _("Wybierz co najmniej jedną grupę albo wyłącz ograniczenie."))
        return cleaned


class ScopeForm(ScopeFieldsForm):
    """„Ogranicz do grup” dla istniejącego konta (prefiks = id użytkownika, bo formularzy jest kilka na stronie)."""


class UserCreateForm(StyledMixin, ScopeFieldsForm):
    username = forms.CharField(label=_("Login"), max_length=150)
    password = forms.CharField(label=_("Hasło"), widget=forms.PasswordInput, min_length=10)
    role = forms.ChoiceField(label=_("Rola"),
                             choices=[(OPERATOR_GROUP, _("Operator treści")), (ADMIN_GROUP, _("Administrator"))])
    field_order = ["username", "password", "role", "limit", "scope_groups"]

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("limit") and cleaned.get("role") == ADMIN_GROUP:
            self.add_error("limit", _("Administrator zawsze widzi wszystkie ekrany; ograniczenie dotyczy operatorów."))
        return cleaned

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if get_user_model().objects.filter(username__iexact=username).exists():
            raise forms.ValidationError(_("Taki login już istnieje."))
        return username

    def clean_password(self):
        password = self.cleaned_data["password"]
        validate_password(password)
        return password

    def save(self):
        from .scope import set_scope

        user = get_user_model().objects.create_user(self.cleaned_data["username"], password=self.cleaned_data["password"])
        user.groups.add(AuthGroup.objects.get(name=self.cleaned_data["role"]))
        if self.cleaned_data["limit"]:
            set_scope(user, self.cleaned_data["scope_groups"])
        return user


class AccountPasswordForm(StyledMixin, PasswordChangeForm):
    """Zmiana własnego hasła (strona „Moje konto”): stare hasło i dwa razy nowe."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["old_password"].label = _("Obecne hasło")
        self.fields["new_password1"].label = _("Nowe hasło")
        self.fields["new_password1"].help_text = _("Co najmniej 10 znaków.")
        self.fields["new_password2"].label = _("Powtórz nowe hasło")


class UserPasswordForm(StyledMixin, SetPasswordForm):
    """Nowe hasło nadane przez administratora (np. gdy użytkownik zapomniał swojego)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["new_password1"].label = _("Nowe hasło")
        self.fields["new_password1"].help_text = ""
        self.fields["new_password2"].label = _("Powtórz nowe hasło")


class DisplayProfileForm(StyledMixin, forms.ModelForm):
    class Meta:
        model = DisplayProfile
        fields = ["name", "width", "height", "video_codec"]
        labels = {"name": _("Nazwa"), "width": _("Szerokość"), "height": _("Wysokość"), "video_codec": _("Kodek")}
        widgets = {"width": forms.NumberInput(attrs={"min": 320, "max": 7680}),
                   "height": forms.NumberInput(attrs={"min": 240, "max": 7680})}

    def clean(self):
        cleaned = super().clean()
        for field in ("width", "height"):
            value = cleaned.get(field)
            if value is not None and not 240 <= value <= 7680:
                self.add_error(field, _("Podaj wartość od 240 do 7680 pikseli."))
        return cleaned


class MailSettingsForm(StyledMixin, forms.ModelForm):
    smtp_password = forms.CharField(label=_("Hasło SMTP"), required=False,
                                    widget=forms.PasswordInput(render_value=False),
                                    help_text=_("Pozostaw puste, aby nie zmieniać."))

    class Meta:
        model = MailSettings
        fields = ["smtp_host", "smtp_port", "smtp_encryption", "smtp_username", "smtp_password", "from_email",
                  "from_name", "recipients", "quiet_enabled", "quiet_from", "quiet_to"]
        widgets = {
            "recipients": forms.Textarea(attrs={"rows": 4, "placeholder": _("it@firma.pl")}),
            "quiet_from": TimePickInput(),
            "quiet_to": TimePickInput(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.smtp_password:
            self.fields["smtp_password"].widget.attrs["placeholder"] = "••••••••"

    def clean_recipients(self):
        lines = [line.strip() for line in self.cleaned_data["recipients"].replace(",", "\n").splitlines()]
        bad = []
        for address in filter(None, lines):
            try:
                forms.EmailField().clean(address)
            except forms.ValidationError:
                bad.append(address)
        if bad:
            raise forms.ValidationError(_("Niepoprawne adresy: %(addresses)s") % {"addresses": ", ".join(bad)})
        return "\n".join(filter(None, lines))

    def save(self, commit=True):
        obj = super().save(commit=False)
        new_password = self.cleaned_data.get("smtp_password")
        obj.smtp_password = new_password if new_password else MailSettings.load().smtp_password
        if commit:
            obj.save()
        return obj


class TestMailForm(StyledMixin, forms.Form):
    address = forms.EmailField(label=_("Adres testowy"))


DEFAULT_IMAGE_DURATION = settings.EKRANIS_DEFAULT_IMAGE_DURATION


class RemoteBackupForm(StyledMixin, forms.Form):
    """Kopia poza serwerem (NAS). Te same reguły sprawdza jeszcze raz wykonawca na hoście."""

    MODES = [("off", _("Wyłączona")), ("smb", _("Udział SMB (Windows, NAS)")), ("ssh", _("rsync przez SSH"))]
    SMB_VERSIONS = [("3.1.1", "SMB 3.1.1"), ("3.0", "SMB 3.0"), ("2.1", "SMB 2.1"), ("2.0", "SMB 2.0")]
    NAME = r"[A-Za-z0-9._-]+"

    mode = forms.ChoiceField(label=_("Rodzaj"), choices=MODES,
                             widget=forms.Select(attrs={"data-toggle-sections": "nas"}))
    smb_share = forms.RegexField(label=_("Udział"), required=False,
                                 regex=r"^//[A-Za-z0-9.-]{1,253}/[A-Za-z0-9._$-]{1,80}$",
                                 help_text=_("np. //nas.firma.local/kopie albo //192.168.50.20/kopie"),
                                 error_messages={"invalid": _("Format: //serwer/udział (bez spacji).")})
    smb_subdir = forms.RegexField(label=_("Folder w udziale"), required=False,
                                  regex=rf"^((?!\.\.){NAME}(/(?!\.\.){NAME})*)?$",
                                  help_text=_("opcjonalnie, np. ekranis"),
                                  error_messages={"invalid": _("Litery, cyfry, . _ - oraz / między folderami.")})
    smb_user = forms.RegexField(label=_("Użytkownik"), required=False, regex=r"^[A-Za-z0-9._@-]{1,64}$")
    smb_password = forms.CharField(label=_("Hasło"), required=False, max_length=256,
                                   widget=forms.PasswordInput(render_value=False),
                                   help_text=_("Pozostaw puste, aby nie zmieniać zapisanego."))
    smb_domain = forms.RegexField(label=_("Domena"), required=False, regex=r"^[A-Za-z0-9.-]{0,64}$",
                                  help_text=_("opcjonalnie, dla kont domenowych"))
    smb_port = forms.IntegerField(label=_("Port"), required=False, min_value=1, max_value=65535, initial=445)
    smb_vers = forms.ChoiceField(label=_("Wersja SMB"), choices=SMB_VERSIONS, initial="3.0")
    ssh_host = forms.RegexField(label=_("Serwer (NAS)"), required=False, regex=r"^[A-Za-z0-9.-]{1,253}$",
                                help_text=_("nazwa albo adres IP"))
    ssh_port = forms.IntegerField(label=_("Port SSH"), required=False, min_value=1, max_value=65535, initial=22)
    ssh_user = forms.RegexField(label=_("Użytkownik"), required=False, regex=r"^[A-Za-z0-9._-]{1,32}$")
    ssh_path = forms.RegexField(label=_("Katalog na NAS"), required=False,
                                regex=rf"^/((?!\.\.){NAME}(/(?!\.\.){NAME})*)?$",
                                help_text=_("np. /volume1/ekranis"),
                                error_messages={"invalid": _("Ścieżka od /, bez spacji i bez ..")})

    REQUIRED = {"smb": ["smb_share", "smb_user"], "ssh": ["ssh_host", "ssh_user", "ssh_path"]}

    def __init__(self, *args, has_password=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.has_password = has_password

    def clean_smb_password(self):
        value = self.cleaned_data.get("smb_password", "")
        if any(c in value for c in "\r\n\0"):
            raise forms.ValidationError(_("Hasło nie może zawierać znaków nowej linii."))
        return value

    def clean(self):
        cleaned = super().clean()
        mode = cleaned.get("mode")
        for name in self.REQUIRED.get(mode, []):
            if not cleaned.get(name):
                self.add_error(name, _("To pole jest wymagane dla wybranego rodzaju."))
        if mode == "smb" and not cleaned.get("smb_password") and not self.has_password:
            self.add_error("smb_password", _("Podaj hasło do udziału."))
        return cleaned

    def payload(self):
        data = {k: ("" if v is None else str(v)) for k, v in self.cleaned_data.items()}
        data["smb_port"] = data["smb_port"] or "445"
        data["ssh_port"] = data["ssh_port"] or "22"
        return data


class DisplayHoursForm(StyledMixin, forms.Form):
    """Okno godzin pracy ekranu (grupa albo urządzenie)."""

    days_list = forms.MultipleChoiceField(label=_("Dni"), choices=DAYS, widget=forms.CheckboxSelectMultiple,
                                          initial=["0", "1", "2", "3", "4"])
    start_time = forms.TimeField(label=_("Włącz o"), widget=TimePickInput(),
                                 initial="07:00")
    end_time = forms.TimeField(label=_("Wygaś o"), widget=TimePickInput(),
                               initial="19:00", help_text=_("Może być po północy, np. 22:00–06:00."))

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("start_time") and cleaned.get("start_time") == cleaned.get("end_time"):
            raise forms.ValidationError(_("Godzina włączenia i wygaszenia nie mogą być takie same."))
        return cleaned

    @property
    def days(self):
        return "".join(sorted(self.cleaned_data["days_list"]))
