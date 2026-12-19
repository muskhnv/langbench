---
title: Calendar calculator
tags: hard, dates, parsing, errors, arithmetic
time_limit: 5
---
Answer date queries over the proleptic Gregorian calendar. No time zones, no times of day, only dates.

## Calendar rules

- The Gregorian rules apply to every year from 0001 to 9999, including years before 1582 (no Julian calendar, no skipped days). There is no year 0000.
- A year is a leap year if it is divisible by 4, except that a year divisible by 100 is a leap year only if it is also divisible by 400. So 2024, 2000, 0400 and 0004 are leap years; 2023, 1900, 2100 and 0100 are not.
- Month lengths: January 31, February 28 (29 in a leap year), March 31, April 30, May 31, June 30, July 31, August 31, September 30, October 31, November 30, December 31.
- 0001-01-01 is a Monday, and the days of the week repeat every 7 days without interruption (so 2000-01-01 is a Saturday and 9999-12-31 is a Friday).
- The supported range is 0001-01-01 to 9999-12-31 inclusive. No date outside it is ever accepted or printed.

## Input

The input is ASCII; the only whitespace characters in it are space, tab and line feed (no carriage returns). Each line is one query. Tokens are separated by one or more spaces or tabs; spaces and tabs at the start and end of a line are ignored. Blank lines (empty, or only spaces and tabs) are ignored and print nothing. Every other line prints exactly one line. Every line, including the last, ends with `\n`.

Argument formats (a "digit" is one of `0`–`9`):

- **date** `D`: exactly 10 characters: 4 digits, `-`, 2 digits, `-`, 2 digits (`YYYY-MM-DD`). It is a *valid date* if, in addition, the year is 0001–9999, the month 01–12 and the day from 01 to the length of that month. So `2024-1-05`, `02024-01-05`, `2024/01/05`, `+024-01-05` and `20240105` are not valid dates, and neither are `0000-01-01`, `2023-02-29`, `1900-02-29` or `2024-04-31`.
- **month** `M`: exactly 7 characters: 4 digits, `-`, 2 digits (`YYYY-MM`); valid if the year is 0001–9999 and the month 01–12.
- **ISO week date** `W`: exactly 10 characters: 4 digits, `-`, an uppercase `W`, 2 digits, `-`, 1 digit (`YYYY-Www-d`); valid if the year is 0001–9999, `d` is 1–7 and `ww` is from 01 to the number of ISO weeks of that year (52 or 53, see below).
- **number** `N`: an optional `-` followed by 1 to 7 digits. Leading zeros are allowed (`007` is 7) and `-0` is 0. A `+` sign, a decimal point, or 8 or more digits make it malformed.
- **count** `K`: exactly one of `1`, `2`, `3`, `4`, `5`, `-1`, `-2`, `-3`, `-4`, `-5` (so `0`, `6`, `01`, `+1` and `-0` are malformed).
- **weekday name** `WD`: exactly one of `Mon`, `Tue`, `Wed`, `Thu`, `Fri`, `Sat`, `Sun` (case-sensitive).

Every date that is printed uses the `YYYY-MM-DD` format with zero padding, e.g. `0042-03-07`.

## ISO weeks

ISO weeks run from Monday to Sunday, and each week belongs to the ISO year in which its Thursday falls. For a date `D`, let `T` be the Thursday of the Monday-to-Sunday week that contains `D`. Then:

- the ISO year is the calendar year of `T`;
- the ISO week number is `1 + (t - 1) / 7` (integer division), where `t` is the day of the year of `T` (January 1 is day 1);
- the ISO weekday is 1 for Monday through 7 for Sunday.

As a consequence, January 1–3 can belong to the last week of the previous ISO year, and December 29–31 can belong to week 01 of the next ISO year. Week 01 of a year is the week that contains its January 4. An ISO year has 53 weeks if its January 1 is a Thursday, or if it is a leap year and its January 1 is a Wednesday; otherwise it has 52 weeks. Examples: 2020-12-31 is `2020-W53-4`, 2021-01-03 is `2020-W53-7`, 2021-01-04 is `2021-W01-1`, 2019-12-30 is `2020-W01-1`; 2020 has 53 weeks (leap year starting on a Wednesday), 2021 and 2014 have 52. For every date in the supported range the ISO year is between 0001 and 9999: 0001-01-01 is `0001-W01-1` and 9999-12-31 is `9999-W52-5`.

## Queries

Commands are case-sensitive.

- `valid D` (D may be any token): `YES` if D is a valid date, `NO` otherwise.
- `weekday D`: the English name of the day of the week: `Monday`, `Tuesday`, `Wednesday`, `Thursday`, `Friday`, `Saturday` or `Sunday`.
- `add D N`: the date N days after D (before D if N is negative).
- `diff D1 D2`: the signed number of days from D1 to D2, i.e. D2 − D1, as a plain integer (`diff 2024-01-01 2024-01-31` prints `30`, `diff 2024-01-31 2024-01-01` prints `-30`, equal dates print `0`).
- `addmonths D N`: with D = Y-M-d, take the month that is N months after month M of year Y (N may be negative; months carry into years, so 2024-12 plus 1 month is 2025-01 and 2024-01 minus 1 month is 2023-12). The day is d, or the length of that target month if d is larger (end-of-month clamping). Examples: `addmonths 2024-01-31 1` is 2024-02-29, `addmonths 2023-01-31 1` is 2023-02-28, `addmonths 2024-03-31 -1` is 2024-02-29, and `addmonths 2024-01-31 2` is 2024-03-31. Every query starts from its own D: clamping in an earlier query has no effect on later ones. If the target year is outside 0001–9999 the result is out of range.
- `isoweek D`: the ISO week date of D as `YYYY-Www-d`, with the ISO year padded to 4 digits and the week to 2 digits, e.g. `2020-W53-4`.
- `fromiso W`: the date whose ISO week date is W.
- `nth K WD M`: if K is positive, the K-th day named WD in month M (`1` is the first); if K is negative, the |K|-th such day counted from the end of the month (`-1` is the last). Prints `NONE` if the month has fewer than |K| such days.
- `workdays D1 D2`: the number of dates `d` with min(D1, D2) ≤ `d` ≤ max(D1, D2) (both ends included, and the order of the two arguments does not matter) that are a Monday, Tuesday, Wednesday, Thursday or Friday and are not a holiday.
- `holiday D`: marks D as a holiday and prints `OK`. A holiday affects only `workdays` queries on later lines, and holidays are never removed. Marking the same date again prints `OK` and changes nothing (a date is never counted as two holidays). A holiday on a Saturday or Sunday changes nothing either, since those days are never counted.

## Errors

Checks are applied in this order, and only the first failing one is reported:

1. Unknown command, or the wrong number of arguments for the command: `ERROR bad query`.
2. Then the arguments, from left to right; the first invalid argument is reported:
   - a date, month or ISO week date argument that is malformed or not valid: `ERROR invalid date`;
   - a number `N` or count `K` that is malformed: `ERROR bad number`;
   - a weekday name that is malformed: `ERROR bad weekday`.
3. A result date (of `add`, `addmonths` or `fromiso`) outside 0001-01-01 … 9999-12-31: `ERROR out of range`.

So `add 2024-13-01 +5` prints `ERROR invalid date`, `nth 0 xyz 2024-13` prints `ERROR bad number`, and `fromiso 9999-W52-6` (which would be 10000-01-01) prints `ERROR out of range`. `valid` never reports an invalid date: it prints `NO`. A `holiday` line with an invalid date prints the error and marks nothing.

## Limits

At most 3 000 non-blank lines per input, each at most 100 characters long, and dates are spread over the whole range. Speed is not the main point of this task: per query, looping over the years since 0001 (about 10 000 iterations) is fast enough in every language. Stepping through the calendar one day at a time (up to 3.65 million steps per query) is too slow, in every language.

### Example input
```text
valid 1900-02-29
valid 2000-02-29
weekday 2024-02-29
add 2024-02-28 2
add 0001-01-01 -1
diff 2024-03-01 2023-03-01
addmonths 2024-01-31 1
isoweek 2021-01-03
fromiso 2021-W53-1
nth -1 Fri 2024-02
nth 5 Fri 2024-02

holiday 2024-12-25
holiday 2024-12-28
workdays 2024-12-31 2024-12-23
Add 2024-01-01 1
add 2024-01-01 +5
```

### Example output
```text
NO
YES
Thursday
2024-03-01
ERROR out of range
-366
2024-02-29
2020-W53-7
ERROR invalid date
2024-02-23
NONE
OK
OK
6
ERROR bad query
ERROR bad number
```
