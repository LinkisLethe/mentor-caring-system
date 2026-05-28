"""Timezone formatting helpers for Beijing-time display."""

from datetime import timezone, timedelta


BEIJING_TZ = timezone(timedelta(hours=8), "Asia/Shanghai")


def as_beijing_datetime(value):
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(BEIJING_TZ)


def format_beijing_datetime(value):
    local_value = as_beijing_datetime(value)
    return local_value.strftime("%Y-%m-%d %H:%M:%S") if local_value else None
