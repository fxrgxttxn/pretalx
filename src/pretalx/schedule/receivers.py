# SPDX-FileCopyrightText: 2018-present Tobias Kunze
# SPDX-License-Identifier: AGPL-3.0-only WITH LicenseRef-Pretalx-AGPL-3.0-Terms

import datetime as dt

from django.dispatch import receiver
from django.utils.timezone import now

from pretalx.common.signals import (
    minimum_interval,
    periodic_task,
    register_data_exporters,
)


@receiver(signal=periodic_task)
@minimum_interval(minutes_after_success=30)
def send_talk_reminders_periodic(sender, **kwargs):
    from pretalx.event.models import Event  # noqa: PLC0415 -- receiver
    from pretalx.schedule.tasks import task_send_talk_reminders  # noqa: PLC0415 -- receiver

    # Events whose date range can contain tomorrow in any timezone. The exact
    # local day is checked per event by the task.
    today = now().date()
    events = Event.objects.filter(
        date_from__lte=today + dt.timedelta(days=2),
        date_to__gte=today - dt.timedelta(days=1),
    )
    for slug in events.values_list("slug", flat=True):
        task_send_talk_reminders.apply_async(args=(slug,), ignore_result=True)


@receiver(register_data_exporters, dispatch_uid="exporter_builtin_ical")
def register_ical_exporter(sender, **kwargs):
    from pretalx.schedule.interfaces.exporters import ICalExporter  # noqa: PLC0415 -- receiver

    return ICalExporter


@receiver(register_data_exporters, dispatch_uid="exporter_builtin_faved_ical")
def register_faved_ical_exporter(sender, **kwargs):
    from pretalx.schedule.interfaces.exporters import FavedICalExporter  # noqa: PLC0415 -- receiver

    return FavedICalExporter


@receiver(register_data_exporters, dispatch_uid="exporter_builtin_xml")
def register_xml_exporter(sender, **kwargs):
    from pretalx.schedule.interfaces.exporters import FrabXmlExporter  # noqa: PLC0415 -- receiver

    return FrabXmlExporter


@receiver(register_data_exporters, dispatch_uid="exporter_builtin_xcal")
def register_xcal_exporter(sender, **kwargs):
    from pretalx.schedule.interfaces.exporters import FrabXCalExporter  # noqa: PLC0415 -- receiver

    return FrabXCalExporter


@receiver(register_data_exporters, dispatch_uid="exporter_builtin_json")
def register_json_exporter(sender, **kwargs):
    from pretalx.schedule.interfaces.exporters import FrabJsonExporter  # noqa: PLC0415 -- receiver

    return FrabJsonExporter
