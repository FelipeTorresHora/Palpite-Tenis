from django.db import models


class DailyReportDeliveryQuerySet(models.QuerySet):
    def sent(self):
        return self.filter(status=DailyReportDelivery.Status.SENT)

    def sent_exists(self, report_date, report_type):
        return self.sent().filter(report_date=report_date, report_type=report_type).exists()


class DailyReportDelivery(models.Model):
    class ReportType(models.TextChoices):
        PREVIEW = "preview", "Previa diaria"
        CLOSING = "closing", "Fechamento diario"
        RECONCILIATION = "reconciliation", "Reconciliacao"
        FAILURE = "failure", "Falha operacional"

    class Status(models.TextChoices):
        PENDING = "pending", "Pendente"
        SENT = "sent", "Enviado"
        SKIPPED = "skipped", "Ignorado"
        FAILED = "failed", "Falhou"

    report_date = models.DateField()
    report_type = models.CharField(max_length=20, choices=ReportType.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    attempt = models.PositiveIntegerField(default=1)
    final_attempt = models.BooleanField(default=False)
    sent_at = models.DateTimeField(null=True, blank=True)
    telegram_chat_id = models.CharField(max_length=120, blank=True)
    telegram_message_ids = models.JSONField(default=list, blank=True)
    payload_hash = models.CharField(max_length=64, blank=True)
    summary = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = DailyReportDeliveryQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["report_date"]),
            models.Index(fields=["report_type"]),
            models.Index(fields=["status"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["report_date", "report_type"],
                condition=models.Q(status="sent"),
                name="unique_sent_daily_report_delivery",
            )
        ]

    def __str__(self):
        return f"{self.report_date} {self.report_type} {self.status}"
