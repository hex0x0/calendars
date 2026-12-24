#!/usr/bin/env python3
"""generate_chinese_holidays_ics.py

Generate two separate .ics calendar files, each combining the Chinese public
holiday notices (国务院办公厅关于节假日安排的通知) of one or more years:

1. ``holidayCal-co.ics`` - only holiday days (法定节假日，仅含放假日)
2. ``holidayCal-wo.ics`` - only compensated workdays (调休补班日，仅含上班日)

Notices currently embedded below, one per year (see ``YEAR_NOTICES``):

2026年 (https://www.gov.cn/zhengce/content/202511/content_7047090.htm):
    一、元旦：1月1日（周四）至3日（周六）放假调休，共3天。1月4日（周日）上班。
    二、春节：2月15日（农历腊月二十八、周日）至23日（农历正月初七、周一）放假
        调休，共9天。2月14日（周六）、2月28日（周六）上班。
    三、清明节：4月4日（周六）至6日（周一）放假，共3天。
    四、劳动节：5月1日（周五）至5日（周二）放假调休，共5天。5月9日（周六）上班。
    五、端午节：6月19日（周五）至21日（周日）放假，共3天。
    六、中秋节：9月25日（周五）至27日（周日）放假，共3天。
    七、国庆节：10月1日（周四）至7日（周三）放假调休，共7天。9月20日（周日）、
        10月10日（周六）上班。

2027年 (https://www.gov.cn/):
    一、元旦：1月1日（周五）至3日（周日）放假，共3天。
    二、春节：2月5日（农历除夕、周五）至13日（农历正月初八、周六）放假调休，
        共9天。1月31日（周日）、2月14日（周日）上班。
    三、清明节：4月3日（周六）至5日（周一）放假，共3天。
    四、劳动节：5月1日（周六）至5日（周三）放假调休，共5天。5月8日（周六）上班。
    五、端午节：6月9日（周三）放假，共1天。
    六、中秋节：9月15日（周三）放假，共1天。
    七、国庆节：10月1日（周五）至7日（周四）放假调休，共7天。9月26日（周日）、
        10月9日（周六）上班。

Every date above has been cross-checked against its stated weekday
(``verify_weekdays`` does this at runtime for every configured year).

Each ``Holiday.description`` already ends with the full notice URL for its
year (appended once when the ``Holiday`` is built), so event descriptions
never need to look up the URL separately.

The generated holidays-only / workdays-only .ics files combine the events of
every year configured in ``YEAR_NOTICES``, so adding a new year's notice to
that list is enough to include it in the output.

Usage:
    python generate_chinese_holidays_ics.py
    python generate_chinese_holidays_ics.py --holidays-output h.ics --workdays-output w.ics
"""

from __future__ import annotations

import argparse
import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

# Python's date.weekday(): Monday=0 ... Sunday=6
WEEKDAY_CN = ["一", "二", "三", "四", "五", "六", "日"]


@dataclass
class Holiday:
    """A single holiday item, already resolved to concrete dates for one
    year. ``description`` already ends with that year's notice URL."""

    name: str
    description: str
    holiday_ranges: list[tuple[dt.date, dt.date]]  # inclusive start/end
    compensate_days: list[dt.date] = field(default_factory=list)

    def holiday_dates(self) -> list[dt.date]:
        dates: list[dt.date] = []
        for start, end in self.holiday_ranges:
            current = start
            while current <= end:
                dates.append(current)
                current += dt.timedelta(days=1)
        return dates


@dataclass(frozen=True)
class HolidaySpec:
    """A single holiday item as written in a year's notice, year-agnostic
    (only month/day, so the same spec shape can be reused across years)."""

    name: str
    description: str
    holiday_ranges_md: list[tuple[tuple[int, int], tuple[int, int]]]
    compensate_days_md: list[tuple[int, int]] = field(default_factory=list)


@dataclass(frozen=True)
class YearNotice:
    """One year's full holiday notice: its source URL, holiday specs, and
    the weekdays stated in the notice (used for runtime verification)."""

    year: int
    notice_url: str
    specs: list[HolidaySpec]
    expected_weekdays: dict[tuple[int, int], str]  # (month, day) -> 周X


YEAR_NOTICES: list[YearNotice] = [
    YearNotice(
        year=2026,
        notice_url="https://www.gov.cn/zhengce/content/202511/content_7047090.htm",
        specs=[
            HolidaySpec(
                name="元旦",
                description=(
                    "一、元旦：1月1日（周四）至3日（周六）放假调休，共3天。"
                    "1月4日（周日）上班。"
                ),
                holiday_ranges_md=[((1, 1), (1, 3))],
                compensate_days_md=[(1, 4)],
            ),
            HolidaySpec(
                name="春节",
                description=(
                    "二、春节：2月15日（农历腊月二十八、周日）至23日（农历正月初七、"
                    "周一）放假调休，共9天。2月14日（周六）、2月28日（周六）上班。"
                ),
                holiday_ranges_md=[((2, 15), (2, 23))],
                compensate_days_md=[(2, 14), (2, 28)],
            ),
            HolidaySpec(
                name="清明节",
                description="三、清明节：4月4日（周六）至6日（周一）放假，共3天。",
                holiday_ranges_md=[((4, 4), (4, 6))],
            ),
            HolidaySpec(
                name="劳动节",
                description=(
                    "四、劳动节：5月1日（周五）至5日（周二）放假调休，共5天。"
                    "5月9日（周六）上班。"
                ),
                holiday_ranges_md=[((5, 1), (5, 5))],
                compensate_days_md=[(5, 9)],
            ),
            HolidaySpec(
                name="端午节",
                description="五、端午节：6月19日（周五）至21日（周日）放假，共3天。",
                holiday_ranges_md=[((6, 19), (6, 21))],
            ),
            HolidaySpec(
                name="中秋节",
                description="六、中秋节：9月25日（周五）至27日（周日）放假，共3天。",
                holiday_ranges_md=[((9, 25), (9, 27))],
            ),
            HolidaySpec(
                name="国庆节",
                description=(
                    "七、国庆节：10月1日（周四）至7日（周三）放假调休，共7天。"
                    "9月20日（周日）、10月10日（周六）上班。"
                ),
                holiday_ranges_md=[((10, 1), (10, 7))],
                compensate_days_md=[(9, 20), (10, 10)],
            ),
        ],
        expected_weekdays={
            (1, 1): "四",
            (1, 3): "六",
            (1, 4): "日",
            (2, 14): "六",
            (2, 15): "日",
            (2, 23): "一",
            (2, 28): "六",
            (4, 4): "六",
            (4, 6): "一",
            (5, 1): "五",
            (5, 5): "二",
            (5, 9): "六",
            (6, 19): "五",
            (6, 21): "日",
            (9, 20): "日",
            (9, 25): "五",
            (9, 27): "日",
            (10, 1): "四",
            (10, 7): "三",
            (10, 10): "六",
        },
    ),
    YearNotice(
        year=2027,
        notice_url="https://www.gov.cn/zhengce/content/202611/content_7085101.htm",
        specs=[
            HolidaySpec(
                name="元旦",
                description="一、元旦：1月1日（周五）至3日（周日）放假，共3天。",
                holiday_ranges_md=[((1, 1), (1, 3))],
            ),
            HolidaySpec(
                name="春节",
                description=(
                    "二、春节：2月5日（农历除夕、周五）至13日（农历正月初八、周六）"
                    "放假调休，共9天。1月31日（周日）、2月14日（周日）上班。"
                ),
                holiday_ranges_md=[((2, 5), (2, 13))],
                compensate_days_md=[(1, 31), (2, 14)],
            ),
            HolidaySpec(
                name="清明节",
                description="三、清明节：4月3日（周六）至5日（周一）放假，共3天。",
                holiday_ranges_md=[((4, 3), (4, 5))],
            ),
            HolidaySpec(
                name="劳动节",
                description=(
                    "四、劳动节：5月1日（周六）至5日（周三）放假调休，共5天。"
                    "5月8日（周六）上班。"
                ),
                holiday_ranges_md=[((5, 1), (5, 5))],
                compensate_days_md=[(5, 8)],
            ),
            HolidaySpec(
                name="端午节",
                description="五、端午节：6月9日（周三）放假，共1天。",
                holiday_ranges_md=[((6, 9), (6, 9))],
            ),
            HolidaySpec(
                name="中秋节",
                description="六、中秋节：9月15日（周三）放假，共1天。",
                holiday_ranges_md=[((9, 15), (9, 15))],
            ),
            HolidaySpec(
                name="国庆节",
                description=(
                    "七、国庆节：10月1日（周五）至7日（周四）放假调休，共7天。"
                    "9月26日（周日）、10月9日（周六）上班。"
                ),
                holiday_ranges_md=[((10, 1), (10, 7))],
                compensate_days_md=[(9, 26), (10, 9)],
            ),
        ],
        expected_weekdays={
            (1, 1): "五",
            (1, 3): "日",
            (1, 31): "日",
            (2, 5): "五",
            (2, 13): "六",
            (2, 14): "日",
            (4, 3): "六",
            (4, 5): "一",
            (5, 1): "六",
            (5, 5): "三",
            (5, 8): "六",
            (6, 9): "三",
            (9, 15): "三",
            (9, 26): "日",
            (10, 1): "五",
            (10, 7): "四",
            (10, 9): "六",
        },
    ),
]


def verify_weekdays(notices: list[YearNotice]) -> None:
    """Sanity-check every date in each ``YearNotice`` against the weekday
    stated in its original notice, to make sure the dates are correct."""

    for notice in notices:
        for (month, day), weekday_cn in notice.expected_weekdays.items():
            date = dt.date(notice.year, month, day)
            actual = WEEKDAY_CN[date.weekday()]
            if actual != weekday_cn:
                raise AssertionError(
                    f"{date:%Y-%m-%d} expected weekday {weekday_cn} but got "
                    f"{actual}. Check the {notice.year} holiday notice data."
                )


def build_holidays_for_year(notice: YearNotice) -> list[Holiday]:
    """Resolve a year-agnostic ``YearNotice`` into concrete ``Holiday``
    objects whose description ends with that year's notice URL."""

    holidays: list[Holiday] = []
    for spec in notice.specs:
        description = f"{spec.description}\n\n放假通知: {notice.notice_url}"
        holiday_ranges = [
            (
                dt.date(notice.year, start_month, start_day),
                dt.date(notice.year, end_month, end_day),
            )
            for (start_month, start_day), (end_month, end_day) in spec.holiday_ranges_md
        ]
        compensate_days = [
            dt.date(notice.year, month, day) for month, day in spec.compensate_days_md
        ]
        holidays.append(
            Holiday(
                name=spec.name,
                description=description,
                holiday_ranges=holiday_ranges,
                compensate_days=compensate_days,
            )
        )
    return holidays


def _format_date(date: dt.date) -> str:
    return date.strftime("%Y%m%d")


def _make_uid(date: dt.date, suffix: str, index: int = 1) -> str:
    return f"{date:%Y%m%d}T{index:06d}_{suffix}"


def _build_event_lines(
        holiday: Holiday,
        date: dt.date,
        day_index: int,
        total_days: int,
        timestamp: str,
        kind: str,
) -> list[str]:
    """Build a VEVENT block for either a holiday day or a compensate day.

    ``kind`` must be either "holiday" or "compensateday".
    """

    dtstart = _format_date(date)
    dtend = _format_date(date + dt.timedelta(days=1))
    dtstamp = f"{date:%Y%m%d}T000000Z"
    uid = _make_uid(date, kind)
    # holiday.description already ends with the notice URL; escape real
    # newlines into literal "\n" sequences as required by RFC 5545 TEXT.
    description = holiday.description.replace("\n", "\\n")

    if kind == "holiday":
        summary = f"{holiday.name} 假期 第{day_index}天/共{total_days}天"
        lines = [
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
    elif kind == "compensateday":
        summary = f"{holiday.name} 补班 第{day_index}天/共{total_days}天"
        lines = [
            "BEGIN:VEVENT",
            f"DTSTART;VALUE=DATE:{dtstart}",
            f"DTEND;VALUE=DATE:{dtend}",
            f"DTSTAMP:{dtstamp}",
            f"UID:{uid}",
            f"CREATED:{timestamp}",
            f"DESCRIPTION:{description}",
            f"LAST-MODIFIED:{timestamp}",
            "SEQUENCE:0",
            "STATUS:TENTATIVE",
            f"SUMMARY:{summary}",
            "TRANSP:OPAQUE",
            "BEGIN:VALARM",
            "TRIGGER:-PT60M",
            "ACTION:DISPLAY",
            f"DESCRIPTION:补班提醒：{summary}",
            "END:VALARM",
            "END:VEVENT",
        ]
    else:
        raise ValueError(f"Unknown kind: {kind}")

    return lines


def generate_events(
        notices: list[YearNotice], timestamp: str
) -> tuple[list[str], list[str]]:
    """Resolve every ``YearNotice`` into ``Holiday`` objects and return the
    combined (holiday_event_lines, workday_event_lines) across all years."""

    holiday_lines: list[str] = []
    workday_lines: list[str] = []

    for notice in notices:
        for holiday in build_holidays_for_year(notice):
            holiday_dates = holiday.holiday_dates()
            total_holiday_days = len(holiday_dates)
            for day_index, date in enumerate(holiday_dates, start=1):
                holiday_lines.extend(
                    _build_event_lines(
                        holiday,
                        date,
                        day_index,
                        total_holiday_days,
                        timestamp,
                        "holiday",
                    )
                )

            compensate_days = sorted(holiday.compensate_days)
            total_compensate_days = len(compensate_days)
            for day_index, date in enumerate(compensate_days, start=1):
                workday_lines.extend(
                    _build_event_lines(
                        holiday,
                        date,
                        day_index,
                        total_compensate_days,
                        timestamp,
                        "compensateday",
                    )
                )

    return holiday_lines, workday_lines


def build_calendar(event_lines: list[str], calname: str, caldesc: str) -> str:
    header = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//hex0x0//China Public Holidays//CN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{calname}",
        f"X-WR-CALDESC:{caldesc}",
        "X-WR-TIMEZONE:Asia/Shanghai",
        "BEGIN:VTIMEZONE",
        "TZID:Asia/Shanghai"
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
    available_years = sorted(notice.year for notice in YEAR_NOTICES)
    parser = argparse.ArgumentParser(
        description=(
            "Generate Chinese public holiday .ics files (a holidays-only "
            "file and a workdays-only file) combining one or more years' "
            "holiday notices."
        )
    )
    parser.add_argument(
        "--years",
        type=int,
        nargs="+",
        choices=available_years,
        default=available_years,
        help=(
            "Years to include in the generated .ics files "
            f"(default: all configured years, i.e. {available_years})"
        ),
    )
    parser.add_argument(
        "--holidays-output",
        default="holidayCal-co.ics",
        help="Output path for the holidays-only .ics file (default: holidayCal-co.ics)",
    )
    parser.add_argument(
        "--workdays-output",
        default="holidayCal-wo.ics",
        help="Output path for the compensated-workdays-only .ics file (default: holidayCal-wo.ics)",
    )
    return parser.parse_args()


def _year_range_label(years: list[int]) -> str:
    sorted_years = sorted(years)
    if len(sorted_years) == 1:
        return f"{sorted_years[0]}年"
    # return "、".join(f"{year}年" for year in sorted_years)
    return f"{sorted_years[0]}-{sorted_years[len(sorted_years)-1]}年"


def main() -> None:
    verify_weekdays(YEAR_NOTICES)

    args = parse_args()
    selected_years = set(args.years)
    notices = [notice for notice in YEAR_NOTICES if notice.year in selected_years]

    if not notices:
        raise SystemExit(f"No configured holiday notice matches years: {args.years}")

    timestamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    holiday_lines, workday_lines = generate_events(notices, timestamp)

    year_label = _year_range_label([notice.year for notice in notices])

    holidays_calendar = build_calendar(
        holiday_lines,
        calname="中国节假日（放假）",
        caldesc=f"{year_label}中国节假日（放假）",
    )
    workdays_calendar = build_calendar(
        workday_lines,
        calname="中国节假日（补班）",
        caldesc=f"{year_label}中国节假日（补班）",
    )

    holidays_path = Path(args.holidays_output)
    workdays_path = Path(args.workdays_output)

    holidays_path.write_text(holidays_calendar, encoding="utf-8", newline="")
    workdays_path.write_text(workdays_calendar, encoding="utf-8", newline="")

    total_items = sum(len(notice.specs) for notice in notices)
    print(
        f"Processed {total_items} holiday notice items across "
        f"{len(notices)} year(s) ({year_label}):"
    )
    print(
        f"  Holidays-only ICS : {holidays_path.resolve()} "
        f"({holiday_lines.count('BEGIN:VEVENT')} events)"
    )
    print(
        f"  Workdays-only ICS : {workdays_path.resolve()} "
        f"({workday_lines.count('BEGIN:VEVENT')} events)"
    )


if __name__ == "__main__":
    main()
