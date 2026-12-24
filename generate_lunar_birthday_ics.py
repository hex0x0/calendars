#!/usr/bin/env python3
"""generate_lunar_birthday_ics.py

Generate a single ``农历生日`` (lunar birthday) .ics calendar file.

Given one or more lunar birthdays -- each a lunar month/day (optionally in a
leap month) plus an event name -- this script uses ``lunar_python`` to
convert every occurrence to its Gregorian (公历) date across a range of
lunar years (default: the next 30 years starting from the current year) and
emits one all-day ``VEVENT`` per occurrence.

Edge cases handled when resolving a lunar month/day to a concrete year:

* Leap month fallback: if a birthday is in a leap month (e.g. 闰二月) but a
  given lunar year has no matching leap month, the regular (non-leap) month
  is used instead, which is the common convention used by lunar-birthday
  reminder apps. A note is appended to the event description when this
  happens.
* Day fallback: if a birthday falls on a day that does not exist in a given
  lunar month that year (e.g. 三十 in a 29-day month), the last day of that
  month is used instead, also noted in the event description.

Interactive usage (default, no --birthday given): the script prompts for one
event at a time (name, lunar month, lunar day, whether it's a leap month) and
keeps asking until you press Enter on an empty name, then prompts for the
start year / number of years / output path (each with a sensible default you
can accept by just pressing Enter):

    $ python generate_lunar_birthday_ics.py
    事件 1 名称（留空结束）：妈妈农历生日
      农历月份（1-12）：8
      农历日期（1-30）：22
      是否为闰月？(y/N)：
      已添加：妈妈农历生日 农历1月1日
    事件 2 名称（留空结束）：

Non-interactive usage (scripting/automation): pass one or more --birthday
values of the form "NAME:MONTH:DAY" or "NAME:MONTH:DAY:leap" to skip the
interactive prompts entirely:

    python generate_lunar_birthday_ics.py --birthday "妈妈农历生日:1:1"
    python generate_lunar_birthday_ics.py \\
        --birthday "妈妈农历生日:1:1" "爸爸农历生日:1:1:leap" \\
        --start-year 2024 --years 30 --output lunar_cal_birthday.ics
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
from dataclasses import dataclass
from pathlib import Path

from lunar_python import Lunar, LunarYear


@dataclass(frozen=True)
class LunarBirthday:
    """One lunar birthday entry: an event name plus a lunar month/day,
    year-agnostic (so the same entry can be resolved across many years)."""

    name: str
    lunar_month: int
    lunar_day: int
    is_leap: bool = False


@dataclass(frozen=True)
class BirthdayOccurrence:
    """A ``LunarBirthday`` resolved to a concrete Gregorian date for one
    lunar year."""

    birthday: LunarBirthday
    lunar_year: int
    ganzhi_year: str
    solar_date: dt.date
    lunar_label: str
    used_leap_fallback: bool
    used_day_fallback: bool
    actual_lunar_day: int


def parse_birthday_arg(raw: str) -> LunarBirthday:
    """Parse a --birthday value of the form ``NAME:MONTH:DAY[:leap]``."""

    parts = raw.split(":")
    if len(parts) not in (3, 4):
        raise argparse.ArgumentTypeError(
            f"Invalid --birthday value {raw!r}; expected 'NAME:MONTH:DAY' or "
            "'NAME:MONTH:DAY:leap'"
        )

    name = parts[0].strip()
    if not name:
        raise argparse.ArgumentTypeError(f"Invalid --birthday value {raw!r}: empty name")

    try:
        month = int(parts[1])
        day = int(parts[2])
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"Invalid --birthday value {raw!r}: month/day must be integers"
        ) from exc

    is_leap = False
    if len(parts) == 4:
        flag = parts[3].strip().lower()
        if flag not in ("leap", "闰"):
            raise argparse.ArgumentTypeError(
                f"Invalid --birthday value {raw!r}: fourth field must be 'leap'"
            )
        is_leap = True

    if not (1 <= month <= 12):
        raise argparse.ArgumentTypeError(f"Invalid --birthday value {raw!r}: month out of range")
    if not (1 <= day <= 30):
        raise argparse.ArgumentTypeError(f"Invalid --birthday value {raw!r}: day out of range")

    return LunarBirthday(name=name, lunar_month=month, lunar_day=day, is_leap=is_leap)


def prompt_int_in_range(prompt: str, min_value: int, max_value: int) -> int:
    """Keep asking until the user enters an integer within [min_value, max_value]."""

    while True:
        raw = input(prompt).strip()
        try:
            value = int(raw)
        except ValueError:
            print(f"    输入无效，请输入 {min_value}-{max_value} 之间的整数。")
            continue
        if not (min_value <= value <= max_value):
            print(f"    输入无效，请输入 {min_value}-{max_value} 之间的整数。")
            continue
        return value


def prompt_yes_no(prompt: str, default: bool = False) -> bool:
    """Ask a y/n question; an empty answer accepts ``default``."""

    while True:
        raw = input(prompt).strip().lower()
        if not raw:
            return default
        if raw in ("y", "yes", "是", "闰"):
            return True
        if raw in ("n", "no", "否"):
            return False
        print("    输入无效，请输入 y 或 n。")


def prompt_int_default(prompt: str, default: int) -> int:
    """Ask for an integer; an empty answer accepts ``default``."""

    while True:
        raw = input(prompt).strip()
        if not raw:
            return default
        try:
            return int(raw)
        except ValueError:
            print("    输入无效，请输入整数。")


def prompt_str_default(prompt: str, default: str) -> str:
    """Ask for a string; an empty answer accepts ``default``."""

    raw = input(prompt).strip()
    return raw if raw else default


def prompt_birthdays_interactively() -> list[LunarBirthday]:
    """Interactively collect one or more lunar birthdays from stdin, one
    event at a time, stopping when the user enters an empty name."""

    birthdays: list[LunarBirthday] = []
    print("请依次输入农历生日事件，事件名称留空结束输入。")
    index = 1
    while True:
        name = input(f"事件 {index} 名称（留空结束）：").strip()
        if not name:
            break
        month = prompt_int_in_range("  农历月份（1-12）：", 1, 12)
        day = prompt_int_in_range("  农历日期（1-30）：", 1, 30)
        is_leap = prompt_yes_no("  是否为闰月？(y/N)：", default=False)
        birthdays.append(LunarBirthday(name=name, lunar_month=month, lunar_day=day, is_leap=is_leap))
        print(f"  已添加：{name} 农历{'闰' if is_leap else ''}{month}月{day}日")
        index += 1

    if not birthdays:
        raise SystemExit("未输入任何农历生日事件，已退出。")
    return birthdays


def resolve_lunar_occurrence(
        birthday: LunarBirthday, lunar_year: int
) -> BirthdayOccurrence | None:
    """Resolve one lunar birthday to a concrete solar date for ``lunar_year``,
    applying the leap-month / overflow-day fallbacks described in the module
    docstring. Returns ``None`` if the lunar year has no usable month at all
    (should not normally happen for a valid 1-12 month)."""

    ly = LunarYear.fromYear(lunar_year)
    used_leap_fallback = False

    target_month = -birthday.lunar_month if birthday.is_leap else birthday.lunar_month
    month_obj = ly.getMonth(target_month)
    if month_obj is None and birthday.is_leap:
        # This lunar year has no leap month matching the birthday's leap
        # month; fall back to the regular (non-leap) month instead.
        month_obj = ly.getMonth(birthday.lunar_month)
        used_leap_fallback = True
    if month_obj is None:
        return None

    day_count = month_obj.getDayCount()
    actual_day = min(birthday.lunar_day, day_count)
    used_day_fallback = actual_day != birthday.lunar_day

    lunar = Lunar.fromYmd(lunar_year, month_obj.getMonth(), actual_day)
    solar = lunar.getSolar()
    solar_date = dt.date(solar.getYear(), solar.getMonth(), solar.getDay())
    ganzhi_year = lunar.getYearInGanZhi()
    lunar_label = f"{ganzhi_year}年{lunar.getMonthInChinese()}月{lunar.getDayInChinese()}"

    return BirthdayOccurrence(
        birthday=birthday,
        lunar_year=lunar_year,
        ganzhi_year=ganzhi_year,
        solar_date=solar_date,
        lunar_label=lunar_label,
        used_leap_fallback=used_leap_fallback,
        used_day_fallback=used_day_fallback,
        actual_lunar_day=actual_day,
    )


def generate_occurrences(
        birthdays: list[LunarBirthday], start_year: int, years: int
) -> list[BirthdayOccurrence]:
    """Resolve every birthday across ``years`` consecutive lunar years
    starting at ``start_year``, returned sorted by solar date."""

    occurrences: list[BirthdayOccurrence] = []
    for birthday in birthdays:
        for offset in range(years):
            occurrence = resolve_lunar_occurrence(birthday, start_year + offset)
            if occurrence is not None:
                occurrences.append(occurrence)
    occurrences.sort(key=lambda o: (o.solar_date, o.birthday.name))
    return occurrences


def _format_date(date: dt.date) -> str:
    return date.strftime("%Y%m%d")


def _make_uid(occurrence: BirthdayOccurrence) -> str:
    # Stable, deterministic UID (independent of CREATED/LAST-MODIFIED) so
    # re-running the script for the same birthday/year keeps the same UID,
    # letting calendar apps update rather than duplicate the event.
    birthday = occurrence.birthday
    key = (
        f"{birthday.name}-{birthday.lunar_month}-{birthday.lunar_day}-"
        f"{birthday.is_leap}-{occurrence.lunar_year}"
    )
    digest = hashlib.md5(key.encode("utf-8")).hexdigest()[:8]
    return f"{occurrence.solar_date:%Y%m%d}T000001_lunarbirthday_{digest}"


def build_event_lines(occurrence: BirthdayOccurrence, timestamp: str) -> list[str]:
    dtstart = _format_date(occurrence.solar_date)
    dtend = _format_date(occurrence.solar_date + dt.timedelta(days=1))
    dtstamp = f"{occurrence.solar_date:%Y%m%d}T000000Z"
    uid = _make_uid(occurrence)

    summary = occurrence.birthday.name
    description = f"{occurrence.birthday.name}\\n农历：{occurrence.lunar_label}"
    if occurrence.used_leap_fallback:
        description += (
            f"\\n（注：{occurrence.ganzhi_year}年无闰{occurrence.birthday.lunar_month}月，"
            f"已按平{occurrence.birthday.lunar_month}月计算）"
        )
    if occurrence.used_day_fallback:
        description += (
            f"\\n（注：该月共{occurrence.actual_lunar_day}天，无{occurrence.birthday.lunar_day}日，"
            f"已按第{occurrence.actual_lunar_day}天计算）"
        )

    return [
        "BEGIN:VEVENT",
        f"DTSTART;VALUE=DATE:{dtstart}",
        f"DTEND;VALUE=DATE:{dtend}",
        f"DTSTAMP:{dtstamp}",
        f"UID:{uid}",
        f"CREATED:{timestamp}",
        f"DESCRIPTION:{description}",
        f"LAST-MODIFIED:{timestamp}",
        "SEQUENCE:0",
        "STATUS:CONFIRMED",
        f"SUMMARY:{summary}",
        "TRANSP:TRANSPARENT",
        "END:VEVENT",
    ]


def build_calendar(event_lines: list[str], calname: str, caldesc: str) -> str:
    header = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//hex0x0//Lunar Birthday//CN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{calname}",
        f"X-WR-CALDESC:{caldesc}",
        "X-WR-TIMEZONE:Asia/Shanghai",
        "BEGIN:VTIMEZONE",
        "TZID:Asia/Shanghai",
        "X-LIC-LOCATION:Asia/Shanghai",
        "BEGIN:STANDARD",
        "TZOFFSETFROM:+0800",
        "TZOFFSETTO:+0800",
        "TZNAME:CST",
        "DTSTART:19700101T000000",
        "END:STANDARD",
        "END:VTIMEZONE",
    ]
    footer = ["END:VCALENDAR"]
    return "\r\n".join(header + event_lines + footer) + "\r\n"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Generate a 农历生日 (lunar birthday) .ics calendar: given one or "
            "more lunar birthdays (lunar month/day and an event name), use "
            "lunar_python to convert each occurrence to its Gregorian date "
            "for a range of years (default: the next 30 years)."
        )
    )
    parser.add_argument(
        "--birthday",
        dest="birthdays",
        metavar="NAME:MONTH:DAY[:leap]",
        type=parse_birthday_arg,
        nargs="+",
        default=None,
        help=(
            "One or more lunar birthdays to add, e.g. '妈妈农历生日:1:1' or, for "
            "a leap month, '爸爸农历生日:1:1:leap'. Pass multiple values after "
            "a single --birthday to add several birthdays at once. If omitted, "
            "the script prompts interactively for one or more events instead."
        ),
    )
    parser.add_argument(
        "--start-year",
        type=int,
        default=None,
        help="First lunar year to generate (default: current year; prompted interactively if omitted and --birthday is also omitted)",
    )
    parser.add_argument(
        "--years",
        type=int,
        default=None,
        help=(
            "Number of consecutive lunar years to generate starting at "
            "--start-year (default: 30, i.e. the next 30 years; prompted "
            "interactively if omitted and --birthday is also omitted)"
        ),
    )
    parser.add_argument(
        "--output",
        default=None,
        help=(
            "Output path for the generated .ics file (default: "
            "lunar_cal_birthday.ics; prompted interactively if omitted and "
            "--birthday is also omitted)"
        ),
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    interactive = args.birthdays is None
    default_start_year = args.start_year if args.start_year is not None else dt.date.today().year
    default_years = args.years if args.years is not None else 30
    default_output = args.output if args.output is not None else "lunar_cal_birthday.ics"

    if interactive:
        birthdays = prompt_birthdays_interactively()
        start_year = prompt_int_default(
            f"起始农历年份（默认 {default_start_year}）：", default_start_year
        )
        years = prompt_int_default(f"生成未来多少年（默认 {default_years}）：", default_years)
        output = prompt_str_default(
            f"输出 .ics 文件路径（默认 {default_output}）：", default_output
        )
    else:
        birthdays = args.birthdays
        start_year = default_start_year
        years = default_years
        output = default_output

    if years <= 0:
        raise SystemExit("--years must be a positive integer")

    occurrences = generate_occurrences(birthdays, start_year, years)

    timestamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    event_lines: list[str] = []
    for occurrence in occurrences:
        event_lines.extend(build_event_lines(occurrence, timestamp))

    calendar_text = build_calendar(
        event_lines,
        calname="农历生日",
        caldesc="",
    )

    output_path = Path(output)
    output_path.write_text(calendar_text, encoding="utf-8", newline="")

    end_year = start_year + years - 1
    names = "、".join(dict.fromkeys(b.name for b in birthdays))
    print(
        f"Processed {len(birthdays)} lunar birthday(s) ({names}) across "
        f"{years} year(s) ({start_year}-{end_year}):"
    )
    print(
        f"  Lunar birthday ICS: {output_path.resolve()} "
        f"({event_lines.count('BEGIN:VEVENT')} events)"
    )


if __name__ == "__main__":
    main()
