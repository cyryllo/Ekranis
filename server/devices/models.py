# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import hashlib
import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _


def hash_token(token: str) -> str:
    """Tokeny są losowe (256 bitów), więc wystarczy zwykły sha256."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


class Group(models.Model):
    name = models.CharField(_("nazwa"), max_length=100)
    parent = models.ForeignKey(
        "self",
        verbose_name=_("grupa nadrzędna"),
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="children",
    )

    class Meta:
        verbose_name = _("grupa")
        verbose_name_plural = _("grupy")
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["parent", "name"], name="uniq_group_name_per_parent")]

    def __str__(self):
        return " / ".join(g.name for g in reversed(self.lineage()))

    def lineage(self):
        """Ta grupa i jej przodkowie (od najbliższej). Chroni przed cyklem."""
        chain, seen, node = [], set(), self
        while node is not None and node.pk not in seen:
            chain.append(node)
            seen.add(node.pk)
            node = node.parent
        return chain


class Device(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", _("Oczekuje na akceptację")
        ACTIVE = "active", _("Aktywne")
        BLOCKED = "blocked", _("Zablokowane")

    class Rotation(models.IntegerChoices):
        R0 = 0, "0°"
        R90 = 90, "90°"
        R180 = 180, "180°"
        R270 = 270, "270°"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(_("nazwa"), max_length=100)
    serial = models.CharField(_("numer seryjny CPU"), max_length=64, unique=True)
    mac = models.CharField("MAC", max_length=32, blank=True)
    hostname = models.CharField(max_length=100, blank=True)
    model = models.CharField(_("model"), max_length=100, blank=True)
    os_version = models.CharField(_("system"), max_length=100, blank=True)
    agent_version = models.CharField(_("wersja agenta"), max_length=32, blank=True)
    last_ip = models.GenericIPAddressField(_("ostatnie IP"), null=True, blank=True)
    status = models.CharField(_("status"), max_length=16, choices=Status.choices, default=Status.PENDING)
    groups = models.ManyToManyField(Group, verbose_name=_("grupy"), blank=True, related_name="devices")
    rotation = models.PositiveSmallIntegerField(
        _("obrót obrazu"), choices=Rotation.choices, default=Rotation.R0,
        help_text=_("Używany, dopóki serwer nie przygotowuje plików już obróconych pod profil."),
    )
    profile = models.ForeignKey(
        "library.DisplayProfile",
        verbose_name=_("profil wyświetlania"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    token_hash = models.CharField(max_length=64, unique=True, null=True, blank=True, editable=False)
    created_at = models.DateTimeField(_("dodano"), auto_now_add=True)
    approved_at = models.DateTimeField(_("zaakceptowano"), null=True, blank=True)
    last_seen = models.DateTimeField(_("ostatni kontakt"), null=True, blank=True)
    last_status = models.JSONField(_("ostatni raport"), default=dict, blank=True)
    manifest_version_reported = models.CharField(_("wersja manifestu na urządzeniu"), max_length=64, blank=True)
    alerts_muted_until = models.DateTimeField(_("alerty wyciszone do"), null=True, blank=True)
    screenshot_at = models.DateTimeField(_("ostatni zrzut ekranu"), null=True, blank=True)
    screenshot_brightness = models.FloatField(_("jasność zrzutu (0–255)"), null=True, blank=True)

    class Meta:
        verbose_name = _("urządzenie")
        verbose_name_plural = _("urządzenia")
        ordering = ["name"]

    def __str__(self):
        return self.name

    def issue_token(self) -> str:
        token = new_token()
        self.token_hash = hash_token(token)
        return token

    def group_ids(self) -> set[int]:
        """Grupy urządzenia razem z ich przodkami (treść z grupy nadrzędnej też obowiązuje)."""
        ids = set()
        for group in self.groups.select_related("parent"):
            ids.update(g.pk for g in group.lineage())
        return ids

    def muted_at(self, now) -> bool:
        return bool(self.alerts_muted_until and self.alerts_muted_until > now)

    def online_at(self, now) -> bool:
        if not self.last_seen:
            return False
        return now - self.last_seen < timedelta(seconds=settings.EKRANIS_OFFLINE_AFTER_SECONDS)

    @property
    def alerts_muted(self) -> bool:
        return self.muted_at(timezone.now())

    @property
    def is_online(self) -> bool:
        return self.online_at(timezone.now())


class EnrollmentToken(models.Model):
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    suggested_name = models.CharField(_("sugerowana nazwa"), max_length=100, blank=True)
    group = models.ForeignKey(Group, verbose_name=_("grupa"), null=True, blank=True, on_delete=models.SET_NULL)
    rotation = models.PositiveSmallIntegerField(_("obrót obrazu"), choices=Device.Rotation.choices, default=0)
    created_at = models.DateTimeField(_("utworzono"), auto_now_add=True)
    expires_at = models.DateTimeField(_("ważny do"))
    used_at = models.DateTimeField(_("użyty"), null=True, blank=True)
    device = models.ForeignKey(Device, verbose_name=_("urządzenie"), null=True, blank=True, on_delete=models.SET_NULL)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        verbose_name = _("token dodawania")
        verbose_name_plural = _("tokeny dodawania")
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.suggested_name or gettext('bez nazwy')} ({self.created_at:%Y-%m-%d})"

    def is_valid(self) -> bool:
        return self.used_at is None and self.expires_at > timezone.now()

    @classmethod
    def create(cls, *, name="", group=None, user=None, ttl_days=None, rotation=0):
        """Zwraca (token, jawna_wartość). Jawna wartość nie jest nigdzie zapisywana."""
        ttl = ttl_days if ttl_days is not None else settings.EKRANIS_ENROLL_TOKEN_TTL_DAYS
        plain = new_token()
        obj = cls.objects.create(
            token_hash=hash_token(plain),
            suggested_name=name,
            group=group,
            rotation=rotation,
            created_by=user,
            expires_at=timezone.now() + timedelta(days=ttl),
        )
        return obj, plain


class Heartbeat(models.Model):
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="heartbeats")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    data = models.JSONField(default=dict)

    class Meta:
        verbose_name = _("raport")
        verbose_name_plural = _("raporty")
        indexes = [models.Index(fields=["device", "-created_at"])]


class Command(models.Model):
    class Kind(models.TextChoices):
        RELOAD = "reload", _("Przeładuj playlistę")
        SYNC = "sync", _("Synchronizuj teraz")
        RESTART_PLAYER = "restart_player", _("Restart odtwarzacza")
        REBOOT = "reboot", _("Restart urządzenia")
        SCREENSHOT = "screenshot", _("Zrzut ekranu")
        DISPLAY_OFF = "display_off", _("Wygaś ekran")
        DISPLAY_ON = "display_on", _("Włącz ekran")
        RETIRE = "retire", _("Wycofaj ekran")
        UPDATE_AGENT = "update_agent", _("Aktualizuj agenta")

    class State(models.TextChoices):
        QUEUED = "queued", _("W kolejce")
        SENT = "sent", _("Wysłane")
        DONE = "done", _("Wykonane")
        FAILED = "failed", _("Błąd")

    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="commands")
    kind = models.CharField(_("polecenie"), max_length=32, choices=Kind.choices)
    args = models.JSONField(default=dict, blank=True)
    state = models.CharField(_("stan"), max_length=16, choices=State.choices, default=State.QUEUED)
    result = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(_("utworzono"), auto_now_add=True)
    sent_at = models.DateTimeField(_("wysłano"), null=True, blank=True)
    finished_at = models.DateTimeField(_("zakończono"), null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        verbose_name = _("polecenie")
        verbose_name_plural = _("polecenia")
        ordering = ["-created_at"]

    def as_payload(self):
        return {"id": self.pk, "kind": self.kind, "args": self.args}


class Event(models.Model):
    device = models.ForeignKey(Device, null=True, blank=True, on_delete=models.CASCADE, related_name="events")
    kind = models.CharField(_("rodzaj"), max_length=50)
    message = models.TextField(_("opis"), blank=True)
    created_at = models.DateTimeField(_("czas"), auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = _("zdarzenie")
        verbose_name_plural = _("zdarzenia")
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.kind}"


class DisplayHours(models.Model):
    """Godziny pracy ekranu: okno, w którym obraz jest włączony (poza oknami ekran jest wygaszony).

    Okno należy do grupy albo do jednego urządzenia. Ekran bierze okna własne, a gdy ich nie ma,
    z najbliższej grupy w górę drzewa, która je ma. Brak okien nigdzie = ekran działa zawsze.
    """

    group = models.ForeignKey(Group, null=True, blank=True, on_delete=models.CASCADE, related_name="display_hours",
                              verbose_name=_("grupa"))
    device = models.ForeignKey(Device, null=True, blank=True, on_delete=models.CASCADE, related_name="display_hours",
                               verbose_name=_("urządzenie"))
    days = models.CharField(_("dni"), max_length=7, default="01234", help_text=_("0=pon … 6=nd"))
    start_time = models.TimeField(_("włącz o"))
    end_time = models.TimeField(_("wygaś o"))

    class Meta:
        verbose_name = _("godziny pracy ekranu")
        verbose_name_plural = _("godziny pracy ekranów")
        ordering = ["days", "start_time"]
        constraints = [
            models.CheckConstraint(
                condition=(models.Q(group__isnull=False, device__isnull=True)
                           | models.Q(group__isnull=True, device__isnull=False)),
                name="display_hours_one_target"),
        ]

    def __str__(self):
        target = self.device or self.group
        return f"{target}: {self.days} {self.start_time:%H:%M}–{self.end_time:%H:%M}"
