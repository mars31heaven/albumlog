#!/usr/bin/env python3
"""Minimal offline album log and wishlist manager: tiny, personal, anti-RateYourMusic."""

import argparse
import difflib
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import unicodedata
from datetime import date, datetime

try:
    import readline  # noqa: F401  (enables arrow keys and line editing in input())
except ImportError:
    pass  # not available (for example on Windows); input() still works

FOLDER = os.path.expanduser("~/.local/share/albumlog")
DATA = os.path.join(FOLDER, "log.tsv")
WISHLIST = os.path.join(FOLDER, "wishlist.tsv")
FIELDS = ["date", "artist", "album", "year", "listen", "favorite",
          "format", "genre", "country"]
OLD_FIELDS = ["date", "artist", "album", "year", "listen", "favorite"]
WISH_FIELDS = ["added", "artist", "album", "priority"]
# Fields that describe the album itself; they are kept the same on every entry.
DETAIL_FIELDS = ["year", "favorite", "format", "genre", "country"]
HEART = "♥"   # favorite in the log
STAR = "★"    # priority on the wishlist
DEFAULT_FORMAT = "digital"
FORMATS = ["digital", "vinyl", "CD", "cassette"]
FORMAT_ALIASES = {
    "d": "digital", "digital": "digital",
    "v": "vinyl", "vinyl": "vinyl", "lp": "vinyl",
    "cd": "CD",
    "k": "cassette", "ca": "cassette", "cas": "cassette",
    "cassette": "cassette", "tape": "cassette",
}
COMMANDS = {"add", "list", "fav", "edit", "rm", "artists", "years", "tags",
            "stats", "wish", "play"}
WISH_COMMANDS = {"add", "list", "edit", "rm", "done", "pick", "star", "play"}

# Sort keys for the list view. Descending for the ones in DESC.
SORTS = {
    "date": lambda r: (r["date"], r["id"]),
    "artist": lambda r: (r["artist"].lower(), r["album"].lower(), r["year"]),
    "album": lambda r: (r["album"].lower(), r["artist"].lower()),
    "year": lambda r: (int(r["year"]) if r["year"].isdigit() else 0,
                       r["artist"].lower()),
    "fav": lambda r: (r["favorite"] == "yes", r["date"], r["id"]),
    "times": lambda r: (r["times"], r["date"], r["id"]),
}
DESC = {"date", "fav", "times"}

WISH_SORTS = {
    "added": lambda r: (r["added"], r["id"]),
    "priority": lambda r: (r["priority"] != "yes", r["added"], r["id"]),
    "artist": lambda r: (r["artist"].lower(), r["album"].lower()),
    "album": lambda r: (r["album"].lower(), r["artist"].lower()),
}

# ISO 3166-1 alpha-2 codes. Only the code is saved in the log.
_COUNTRY_DATA = """\
AD Andorra
AE United Arab Emirates
AF Afghanistan
AG Antigua and Barbuda
AI Anguilla
AL Albania
AM Armenia
AO Angola
AQ Antarctica
AR Argentina
AS American Samoa
AT Austria
AU Australia
AW Aruba
AX Åland Islands
AZ Azerbaijan
BA Bosnia and Herzegovina
BB Barbados
BD Bangladesh
BE Belgium
BF Burkina Faso
BG Bulgaria
BH Bahrain
BI Burundi
BJ Benin
BL Saint Barthélemy
BM Bermuda
BN Brunei
BO Bolivia
BQ Bonaire, Sint Eustatius and Saba
BR Brazil
BS Bahamas
BT Bhutan
BV Bouvet Island
BW Botswana
BY Belarus
BZ Belize
CA Canada
CC Cocos (Keeling) Islands
CD Democratic Republic of the Congo
CF Central African Republic
CG Republic of the Congo
CH Switzerland
CI Côte d'Ivoire
CK Cook Islands
CL Chile
CM Cameroon
CN China
CO Colombia
CR Costa Rica
CU Cuba
CV Cabo Verde
CW Curaçao
CX Christmas Island
CY Cyprus
CZ Czechia
DE Germany
DJ Djibouti
DK Denmark
DM Dominica
DO Dominican Republic
DZ Algeria
EC Ecuador
EE Estonia
EG Egypt
EH Western Sahara
ER Eritrea
ES Spain
ET Ethiopia
FI Finland
FJ Fiji
FK Falkland Islands
FM Micronesia
FO Faroe Islands
FR France
GA Gabon
GB United Kingdom
GD Grenada
GE Georgia
GF French Guiana
GG Guernsey
GH Ghana
GI Gibraltar
GL Greenland
GM Gambia
GN Guinea
GP Guadeloupe
GQ Equatorial Guinea
GR Greece
GS South Georgia and the South Sandwich Islands
GT Guatemala
GU Guam
GW Guinea-Bissau
GY Guyana
HK Hong Kong
HM Heard Island and McDonald Islands
HN Honduras
HR Croatia
HT Haiti
HU Hungary
ID Indonesia
IE Ireland
IL Israel
IM Isle of Man
IN India
IO British Indian Ocean Territory
IQ Iraq
IR Iran
IS Iceland
IT Italy
JE Jersey
JM Jamaica
JO Jordan
JP Japan
KE Kenya
KG Kyrgyzstan
KH Cambodia
KI Kiribati
KM Comoros
KN Saint Kitts and Nevis
KP North Korea
KR South Korea
KW Kuwait
KY Cayman Islands
KZ Kazakhstan
LA Laos
LB Lebanon
LC Saint Lucia
LI Liechtenstein
LK Sri Lanka
LR Liberia
LS Lesotho
LT Lithuania
LU Luxembourg
LV Latvia
LY Libya
MA Morocco
MC Monaco
MD Moldova
ME Montenegro
MF Saint Martin
MG Madagascar
MH Marshall Islands
MK North Macedonia
ML Mali
MM Myanmar
MN Mongolia
MO Macao
MP Northern Mariana Islands
MQ Martinique
MR Mauritania
MS Montserrat
MT Malta
MU Mauritius
MV Maldives
MW Malawi
MX Mexico
MY Malaysia
MZ Mozambique
NA Namibia
NC New Caledonia
NE Niger
NF Norfolk Island
NG Nigeria
NI Nicaragua
NL Netherlands
NO Norway
NP Nepal
NR Nauru
NU Niue
NZ New Zealand
OM Oman
PA Panama
PE Peru
PF French Polynesia
PG Papua New Guinea
PH Philippines
PK Pakistan
PL Poland
PM Saint Pierre and Miquelon
PN Pitcairn Islands
PR Puerto Rico
PS Palestine
PT Portugal
PW Palau
PY Paraguay
QA Qatar
RE Réunion
RO Romania
RS Serbia
RU Russia
RW Rwanda
SA Saudi Arabia
SB Solomon Islands
SC Seychelles
SD Sudan
SE Sweden
SG Singapore
SH Saint Helena, Ascension and Tristan da Cunha
SI Slovenia
SJ Svalbard and Jan Mayen
SK Slovakia
SL Sierra Leone
SM San Marino
SN Senegal
SO Somalia
SR Suriname
SS South Sudan
ST São Tomé and Príncipe
SV El Salvador
SX Sint Maarten
SY Syria
SZ Eswatini
TC Turks and Caicos Islands
TD Chad
TF French Southern Territories
TG Togo
TH Thailand
TJ Tajikistan
TK Tokelau
TL Timor-Leste
TM Turkmenistan
TN Tunisia
TO Tonga
TR Türkiye
TT Trinidad and Tobago
TV Tuvalu
TW Taiwan
TZ Tanzania
UA Ukraine
UG Uganda
UM United States Minor Outlying Islands
US United States
UY Uruguay
UZ Uzbekistan
VA Vatican City
VC Saint Vincent and the Grenadines
VE Venezuela
VG British Virgin Islands
VI U.S. Virgin Islands
VN Vietnam
VU Vanuatu
WF Wallis and Futuna
WS Samoa
YE Yemen
YT Mayotte
ZA South Africa
ZM Zambia
ZW Zimbabwe
"""
COUNTRIES = dict(line.split(" ", 1) for line in _COUNTRY_DATA.splitlines())
NAME_INDEX = {name.casefold(): code for code, name in COUNTRIES.items()}
ALIASES = {
    "uk": "GB", "great britain": "GB", "england": "GB", "scotland": "GB",
    "wales": "GB", "northern ireland": "GB",
    "usa": "US", "united states of america": "US",
    "czech republic": "CZ", "turkey": "TR", "ivory coast": "CI",
}

HELP_EPILOG = """\
quick start:
  albumlog add          log an album (pick one you logged, or Esc for a new one)
  albumlog              browse your albums, one row each
  albumlog -s times     most logged first
  albumlog stats        totals for the log and the wishlist
  albumlog wish add     add an album to the wishlist
  albumlog play pick    play a random digital album in MPD
  albumlog wish play 3  search and play wishlist entry 3 in MPD

commands:
  add               log an album, new or already logged
  list              browse your albums in boxed tables (default command)
  edit ID           edit an entry (Enter keeps a value, "-" clears optional ones)
  fav ID            toggle the favorite heart for the whole album
  rm ID             remove one entry, or all entries of the album
  play ID|pick [fav]
                    search and play a digital album in MPD (see mpd below)
  artists           summary per artist
  years             summary per release year (--listened: per listening year)
  tags [genre|country|format]
                    summary per genre, country or format
  stats             totals for the log and the wishlist (also: --stats)
  wish ...          the wishlist (see below)

how logging works:
  Log an album every time you listen to it. Each time adds one entry with
  its own date. Nothing is refused or overwritten.

  The list shows each album once. The row is the album's first entry, so
  the Date column is the first time you logged it, and the Logged column
  counts its entries. Sort with -s times (most logged first, -r reverses).
  Use --all (-a) to see every entry with its own date.

  A new album asks, in this order: artist, album (the only required
  fields), listen (f/l), year (optional), favorite, format, genres,
  countries, date (default: today).

repeat listen (an album you already logged):
  albumlog add opens fzf with every logged album, for example
     Dinosaur Jr. - Dinosaur  (3x, last 2026-11-19)
  Type to search. Enter picks the album, Esc logs a new album instead.
  Without fzf, or with an empty log, you type artist and album; a match
  (capitals ignored) is treated as a repeat listen.

  Then the script:
   1. shows the saved details, the count, and the first and last dates;
   2. asks about favorite, format, genres and countries, one by one:
        Format: vinyl. Change it? [y/N]
      Enter or n keeps the saved value and skips the field; y opens the
      normal prompt with the saved value as default. Artist, album and
      year are not asked: correct them in the .tsv file, or with:
      albumlog edit ID
   3. uses today's date automatically and says which time this is, for
      example: logging it for the 3rd time on 2026-11-25.
  Changed details are saved on every entry of the album, so the list never
  disagrees with itself.
  wish done ID follows the same flow, without the fzf step.

fields:
  artist      required
  album       required
  listen      f (first time you heard it) or l (heard before you logged).
              Asked for new albums only; repeat entries are saved as last.
              The list shows the listen type of the album's first entry.
  year        optional release year, 1000 to next year; Enter keeps the
              current value, - clears it
  favorite    y or n (default n); shown as ♥
  format      digital (default), vinyl, CD, cassette:
                 digital d     vinyl v, lp     CD cd     cassette k, ca, tape
              c alone is refused because it could mean CD or cassette.
              A missing format counts as digital.
  genres      comma-separated, saved in lowercase without duplicates:
              indie rock, noise pop. Spelling matters: post-rock and
              post rock are different tags.
  countries   optional. At the prompt: Enter opens an fzf menu (type to
              search by name or code, Tab marks several, Enter confirms,
              Esc cancels); or type codes or names: jp, brazil; s skips
              (or keeps the saved value); - clears. Only ISO 3166-1
              alpha-2 codes are saved (JP, US). Tables show the name too
              (JP Japan). Aliases: uk, usa, czech republic, turkey, ivory
              coast. England, Scotland, Wales and Northern Ireland are
              saved as GB. Without fzf you type.
  date        YYYY-MM-DD, no time of day. To backdate an entry, use edit.
  symbols     ♥ favorite in the log      ★ priority on the wishlist

prompts:
  Arrow keys, Home/End and Up/Down history work at every prompt (needs the
  readline module, included with Python on Linux and macOS).

list:
  Options: -s date|times|artist|album|year|fav   -r reverse   -a, --all
           -f favorites   -l first|last   -F FORMAT   -t GENRE (whole tag)
           -c COUNTRY (code or name)   -g TEXT (search)   -n N   --no-page
  date, times and fav start with the newest or highest first; the others
  start A to Z or oldest first. -r flips any of them. -l filters by the
  listen type of the row shown. Filters can be combined.

  Navigation keys in a terminal (piped output prints one full table):
     n / Enter  next page        p  previous page
     d  sort by date             f  favorites first
     a  sort by artist           b  sort by album
     y  sort by year             t  most logged first
     r  reverse the current order
     l  play an album in MPD (l 12 plays #12, or l asks for the number)
     q  quit

edit, fav, rm:
  The # in the normal list is the number of the album's first entry. Use
  --all to see the number of every entry.
  edit ID  asks every field, including artist, album and year, with the
           current values as defaults. The date and listen type change
           only that entry; everything else, including the names, is
           applied to every entry of the album.
  fav ID   switches the heart for every entry of the album.
  rm ID    one entry: confirm with y. Several entries: o removes only that
           one, a removes all of them, c cancels.

summaries and stats:
  artists  -s name|albums|fav|recent       years  -s year|albums|fav
  tags     -s name|albums|fav              all accept -r
  Albums are distinct albums. Listens are entries. ♥ counts distinct
  favorite albums. Albums without a year are grouped under "?" in years.
  stats shows two boxes. Log: listens logged, distinct albums, artists,
  favorite albums, first and last listens, albums per format, the most
  logged album, earliest and latest dates, top genre and top country.
  Wishlist: albums waiting, priority albums, the oldest one waiting, and
  how many are already in your log.

wishlist:
  wish add          add an album (artist, album, priority)
  wish list         show the wishlist (default wish command)
  wish edit ID      edit a wishlist entry
  wish star ID      toggle the priority star
  wish rm ID        remove a wishlist entry
  wish done ID      you listened to it: log it and remove it from the list
  wish pick         pick a random album; offers to play it in MPD
  wish play ID      search and play a wishlist entry in MPD
  List options: -s added|priority|artist|album (default: added, oldest
  first)   -p priority only   -r reverse   -g TEXT search
  Pick option:  -p  pick only among priority albums
  The date added is saved automatically. Adding an album that is already on
  the wishlist is refused. If it is already in your log, you are warned and
  asked to confirm. wish done saves the log first and then removes the
  wishlist entry, so an interruption cannot lose it.

mpd (search and play):
  albumlog can search your MPD database and play an album. It needs a running
  MPD service and nothing else (no mpc, no extra Python modules).

  Where it plays:
     albumlog play ID        play logged album ID (a # from the list)
     albumlog play pick      play a random digital album
     albumlog play pick fav  play a random digital favorite album
     l (or l ID)             in the list: play that row
     wish play ID            play a wishlist entry
     wish pick               after the random pick: "Search and play it in
                             MPD? [y/N]"

  Rules:
   - Logged albums: only albums logged as digital are searched. Vinyl, CD
     and cassette albums are refused with a message.
   - The search is fuzzy. Capitals, accents, punctuation, "&" and "and", a
     leading "The" and brackets such as (Remastered) are ignored, so
     imperfectly tagged albums are still found.
   - One clear match (95% or better) plays at once. If unsure, you get a
     numbered list with year, genre, track count, file formats and the
     folder path of each candidate (no tracklist). Pick a number, or press
     Enter to cancel.
   - Nothing close in the database: "not found in the MPD database".
   - Playing replaces the MPD queue with the album, then starts playback.
   - MPD not running: wish play and play print that it will not work. wish
     pick simply skips the question. In the list, l prints the same message.

  Connection: MPD_HOST and MPD_PORT are used when set (MPD_HOST can be
  password@host or a socket path). Otherwise /run/mpd/socket,
  $XDG_RUNTIME_DIR/mpd/socket and localhost:6600 are tried.
  Folder paths are relative to MPD's music directory. The full path is shown
  when MPD reports it (local socket) or when MPD_MUSIC_DIR is set.
  Needs MPD 0.21 or newer.

storage:
  ~/.local/share/albumlog/log.tsv        every time you logged an album
  ~/.local/share/albumlog/wishlist.tsv   albums you plan to listen to
  UTF-8, tab-separated, with a header row; one row of log.tsv is one entry.
  log.tsv columns:
     date artist album year listen favorite format genre country
  wishlist.tsv columns:
     added artist album priority
  Files from older versions with a note column still load; the column is
  dropped the next time the file is saved.
  Editing by hand: keep the header and one tab between values; yes/no for
  favorite and priority; first/last for listen; one of digital, vinyl, CD,
  cassette for format (lp, cd and similar spellings are corrected on load);
  uppercase country codes (JP, US); an empty year is allowed; one entry per
  line. Entries of the same album are grouped by artist and album, ignoring
  capitals, so when you correct a name, change it on every row of that
  album.
  Writes go through a temporary file, so a crash cannot corrupt the data.
  Back up by copying the albumlog folder. To use a spreadsheet, open a
  file in LibreOffice or Excel with Tab as separator and UTF-8 encoding.

good to know:
  - IDs are row positions, not saved values. They can change after a
    removal; check the # column before using fav, edit, rm or wish star.
  - A repeat is recognized by exact artist and album name (capitals
    ignored), so a typo creates a separate album. Fix it in log.tsv.
  - Renaming an album to match another logged album merges the two.
  - No time of day, no rating, no notes, and no locking (single user).
  - ISO 3166-1 has no entries for England, Scotland, Wales or Kosovo.
  - MPD matching depends on the tags in your MPD database. A badly tagged
    album can show up as "not found" or as a low-percentage choice.

examples:
  albumlog add                     log an album: pick a logged one or Esc for new
  albumlog                         browse albums, newest first
  albumlog -s times                most logged albums first
  albumlog -s times -r             least logged albums first
  albumlog --all                   every single entry, with its own date
  albumlog -f                      favorites only
  albumlog -F vinyl                only albums heard on vinyl
  albumlog -t "indie rock"         only albums with that genre
  albumlog -c japan -s year        only that country, sorted by year
  albumlog -g dinosaur             search artist, album, year, format, tags
  albumlog -l first                only albums whose first entry is a first listen
  albumlog -f -F vinyl -c jp       filters can be combined
  albumlog artists -s albums       artists with the most albums first
  albumlog years --listened        albums logged per listening year
  albumlog tags format             albums per format
  albumlog tags country            albums per country
  albumlog stats                   totals for the log and the wishlist
  albumlog fav 12                  toggle the heart on album 12
  albumlog edit 12                 edit entry 12
  albumlog rm 12                   remove entry 12, or all entries of its album
  albumlog play 12                 search and play logged album 12 in MPD
  albumlog play pick               play a random digital album
  albumlog play pick fav           play a random digital favorite
  albumlog wish add                add an album to the wishlist
  albumlog wish -p                 priority albums on the wishlist
  albumlog wish star 3             toggle priority on wishlist entry 3
  albumlog wish pick -p            random priority album, then offer to play it
  albumlog wish play 3             search and play wishlist entry 3 in MPD
  albumlog wish done 3             move wishlist entry 3 into the log
"""


# ---------- display helpers (same approach as lastfm) ----------

def cw(text):
    """Display width of a string (handles accents and wide characters)."""
    width = 0
    for ch in text:
        if unicodedata.combining(ch):
            continue
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def fit(text, width, right=False):
    if cw(text) > width:
        out, used = "", 0
        for ch in text:
            w = cw(ch)
            if used + w > width - 3:
                break
            out += ch
            used += w
        text = out + "..."
    pad = " " * (width - cw(text))
    return pad + text if right else text + pad


def table(rows, header, right=(), measure=None):
    """Boxed table with a header. `measure` sizes columns from a larger set."""
    ncols = len(header)
    basis = [header] + (measure if measure is not None else rows)
    widths = [max(cw(r[i]) for r in basis) for i in range(ncols)]
    total = shutil.get_terminal_size((80, 24)).columns
    excess = sum(widths) + 3 * ncols + 1 - total

    while excess > 0:
        i = max(range(ncols), key=lambda k: widths[k])
        if widths[i] <= 8:
            break
        widths[i] -= 1
        excess -= 1

    def rule(left, mid, rgt):
        return left + mid.join("─" * (w + 2) for w in widths) + rgt

    def line(r):
        cells = [fit(r[i], widths[i], right=i in right) for i in range(ncols)]
        return "│ " + " │ ".join(cells) + " │"

    print(rule("┌", "┬", "┐"))
    print(line(header))
    print(rule("├", "┼", "┤"))
    for r in rows:
        print(line(r))
    print(rule("└", "┴", "┘"))


def cells(r):
    return (str(r["id"]), r["date"], r["artist"], r["album"], r["year"],
            str(r["times"]), r["listen"], HEART if r["favorite"] == "yes" else "",
            r["format"], r["genre"], r["country"])


HEADER = ("#", "Date", "Artist", "Album", "Year", "Logged", "Listen", HEART,
          "Format", "Genre", "Country")
RIGHT = (0, 4, 5)

WISH_HEADER = ("#", "Added", "Artist", "Album", STAR)
WISH_RIGHT = (0,)


def wish_cells(r):
    return (str(r["id"]), r["added"], r["artist"], r["album"],
            STAR if r["priority"] == "yes" else "")


# ---------- formats, tags and countries ----------

def normalize_format(text):
    """Return the canonical format name, or None if it is not recognized."""
    return FORMAT_ALIASES.get(text.strip().casefold())


def format_arg(text):
    fmt = normalize_format(text)
    if not fmt:
        raise argparse.ArgumentTypeError(
            f"invalid format '{text}' (use digital, vinyl, CD or cassette)")
    return fmt


def tags_of(text):
    return [t.strip() for t in text.split(",") if t.strip()]


def parse_tags(text, lower=False):
    """Normalize a comma-separated tag string: trimmed, no duplicates."""
    seen, out = set(), []
    for t in tags_of(text.replace(";", ",")):
        t = t.lower() if lower else t
        if t.casefold() not in seen:
            seen.add(t.casefold())
            out.append(t)
    return ", ".join(out)


def has_tag(text, wanted):
    return wanted.casefold() in (t.casefold() for t in tags_of(text))


def resolve_country(text):
    """Return the alpha-2 code for a code or a country name, else None."""
    t = text.strip()
    if len(t) == 2 and t.upper() in COUNTRIES:
        return t.upper()
    k = t.casefold()
    if k in ALIASES:
        return ALIASES[k]
    if k in NAME_INDEX:
        return NAME_INDEX[k]
    if len(k) >= 3:
        hits = [c for n, c in NAME_INDEX.items() if n.startswith(k)]
        if len(hits) == 1:
            return hits[0]
    return None


def resolve_list(text):
    """Split a comma-separated string into (codes, unknown tokens)."""
    codes, bad = [], []
    for token in text.replace(";", ",").split(","):
        token = token.strip()
        if not token:
            continue
        code = resolve_country(token)
        if not code:
            bad.append(token)
        elif code not in codes:
            codes.append(code)
    return codes, bad


def country_label(code):
    return f"{code} {COUNTRIES[code]}" if code in COUNTRIES else code


def country_names(text):
    return ", ".join(country_label(c.upper()) for c in tags_of(text))


def pick_countries():
    """Choose countries with fzf, or by typing. Returns codes or None."""
    if shutil.which("fzf"):
        items = sorted(COUNTRIES.items(), key=lambda x: x[1].casefold())
        lines = "\n".join(f"{c}  {n}" for c, n in items)
        try:
            res = subprocess.run(
                ["fzf", "--multi", "--height", "40%", "--reverse",
                 "--prompt", "Country> ",
                 "--header", "Tab: mark several | Enter: confirm | Esc: cancel"],
                input=lines, stdout=subprocess.PIPE, text=True)
        except OSError:
            return None
        if res.returncode != 0:
            return None
        return [ln.split()[0] for ln in res.stdout.splitlines() if ln.strip()]
    print("fzf not found; type country codes or names instead")
    while True:
        ans = clean(input("Countries, comma-separated (Enter to cancel): "))
        if not ans:
            return None
        codes, bad = resolve_list(ans)
        if not bad:
            return codes
        print("unknown: " + ", ".join(bad))


def prompt_countries(current):
    """Enter opens the chooser, s skips (keeps the saved value), - clears."""
    shown = f" [{current}]" if current else ""
    hint = "Enter = choose, s = keep, - = clear" if current \
        else "Enter = choose, s = skip"
    while True:
        ans = clean(input(f"Countries{shown} ({hint}): "))
        if ans.lower() == "s":
            return current
        if ans == "-":
            return ""
        if not ans:
            codes = pick_countries()
            if codes is None:
                return current
        else:
            codes, bad = resolve_list(ans)
            if bad:
                print("unknown: " + ", ".join(bad))
                continue
        print("selected: " + (", ".join(country_label(c) for c in codes)
                              or "none"))
        return ", ".join(codes)


# ---------- storage ----------

def clean(text):
    """Collapse tabs and newlines so one entry always stays on one line."""
    return " ".join(text.split())


def read_tsv(path, fields, default_columns):
    """Read a tab-separated file into dicts with a position-based id.

    Columns that are not in `fields` (for example the old note column)
    are ignored, so they disappear the next time the file is saved.
    """
    rows = []
    if not os.path.isfile(path):
        return rows
    columns = default_columns  # files without a header use this layout
    first = fields[0] + "\t"
    with open(path, encoding="utf-8", newline="") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line:
                continue
            if line.startswith(first):
                columns = line.split("\t")
                continue
            r = {k: "" for k in fields}
            r.update((c, v) for c, v in zip(columns, line.split("\t"))
                     if c in fields)
            rows.append(r)
    for i, r in enumerate(rows, 1):
        r["id"] = i
    return rows


def write_tsv(path, fields, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), text=True)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\t".join(fields) + "\n")
        for r in rows:
            f.write("\t".join(clean(r[k]) for k in fields) + "\n")
    os.replace(tmp, path)


def load():
    rows = read_tsv(DATA, FIELDS, OLD_FIELDS)
    for r in rows:
        # Missing format counts as digital; common spellings are corrected.
        r["format"] = (normalize_format(r["format"]) or r["format"]
                       if r["format"] else DEFAULT_FORMAT)
    return rows


def save(rows):
    write_tsv(DATA, FIELDS, rows)


def wload():
    return read_tsv(WISHLIST, WISH_FIELDS, WISH_FIELDS)


def wsave(rows):
    write_tsv(WISHLIST, WISH_FIELDS, rows)


def find(rows, entry_id):
    for r in rows:
        if r["id"] == entry_id:
            return r
    sys.exit(f"no entry with id {entry_id}")


# ---------- albums and entries ----------

def album_key(r):
    return (r["artist"].casefold(), r["album"].casefold())


def album_entries(rows, key):
    """All entries (listens) of one album."""
    return [x for x in rows if album_key(x) == key]


def first_of(group):
    """The first entry of an album: the earliest date, then the earliest row."""
    return min(group, key=lambda x: (x["date"], x["id"]))


def with_counts(rows):
    """Add r["times"], the number of entries of the same album, to every row."""
    counts = {}
    for r in rows:
        counts[album_key(r)] = counts.get(album_key(r), 0) + 1
    for r in rows:
        r["times"] = counts[album_key(r)]
    return rows


def representatives(rows):
    """One row per album: its first entry."""
    best = {}
    for r in rows:
        k = album_key(r)
        if k not in best or (r["date"], r["id"]) < (best[k]["date"], best[k]["id"]):
            best[k] = r
    return list(best.values())


def ordinal(n):
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def pick_logged(rows):
    """Browse the logged albums with fzf. Returns its entries, or None."""
    if not rows:
        return None
    if not shutil.which("fzf"):
        print("fzf not found; type artist and album instead")
        return None
    groups = {}
    for r in rows:
        groups.setdefault(album_key(r), []).append(r)
    items = sorted(groups.values(),
                   key=lambda g: (first_of(g)["artist"].casefold(),
                                  first_of(g)["album"].casefold()))
    lines = "\n".join(
        f"{i}\t{first_of(g)['artist']} - {first_of(g)['album']}  "
        f"({len(g)}x, last {max(x['date'] for x in g)})"
        for i, g in enumerate(items))
    try:
        res = subprocess.run(
            ["fzf", "--delimiter", "\t", "--with-nth", "2..",
             "--height", "40%", "--reverse", "--prompt", "Album> ",
             "--header", "Enter: album already logged | Esc: new album"],
            input=lines, stdout=subprocess.PIPE, text=True)
    except OSError:
        return None
    if res.returncode != 0 or not res.stdout.strip():
        return None
    return items[int(res.stdout.split("\t", 1)[0])]


# ---------- MPD (search and play) ----------

MPD_TIMEOUT = 30
MIN_MATCH = 0.60      # below this a candidate is not shown
SURE_MATCH = 0.95     # a single match at or above this plays without asking
MAX_CHOICES = 8
MPD_DOWN = ("MPD is not running on this machine (checked MPD_HOST/MPD_PORT, "
            "the default sockets and localhost:6600)")


class MPDError(Exception):
    pass


class MPD:
    """A very small MPD protocol client (standard library only)."""

    def __init__(self, sock):
        self.sock = sock
        self.reader = sock.makefile("rb")

    def send(self, text):
        """Send a command (or a command list). Returns [(key, value), ...]."""
        self.sock.sendall((text + "\n").encode("utf-8"))
        out = []
        while True:
            raw = self.reader.readline()
            if not raw:
                raise MPDError("connection closed")
            line = raw.decode("utf-8", "replace").rstrip("\n")
            if line == "OK":
                return out
            if line.startswith("ACK"):
                raise MPDError(line)
            key, _, value = line.partition(": ")
            out.append((key, value))

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def mpd_quote(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def mpd_targets():
    """Return (targets, port, password) from the MPD_* environment."""
    host = os.environ.get("MPD_HOST", "")
    try:
        port = int(os.environ.get("MPD_PORT") or 6600)
    except ValueError:
        port = 6600
    password = ""
    if "@" in host and not host.startswith("@"):
        password, host = host.rsplit("@", 1)
    if host:
        return [host], port, password
    targets = ["/run/mpd/socket"]
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        targets.append(os.path.join(runtime, "mpd", "socket"))
    targets = [t for t in targets if os.path.exists(t)]
    return targets + ["localhost"], port, password


def mpd_connect():
    """Return a connected MPD client, or None if MPD is not reachable."""
    targets, port, password = mpd_targets()
    for target in targets:
        client = None
        try:
            if target.startswith("/"):
                if not hasattr(socket, "AF_UNIX"):
                    continue
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                sock.settimeout(3)
                sock.connect(target)
            else:
                sock = socket.create_connection((target, port), 3)
            client = MPD(sock)
            if not client.reader.readline().startswith(b"OK MPD"):
                client.close()
                continue
            sock.settimeout(MPD_TIMEOUT)
            if password:
                client.send("password " + mpd_quote(password))
            return client
        except (OSError, MPDError):
            if client:
                client.close()
    return None


def mpd_running():
    m = mpd_connect()
    if m:
        m.close()
        return True
    return False


def mpd_norm(text):
    """Lowercase, no accents, no brackets, no punctuation, no leading 'the'."""
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace("&", " and ")
    text = re.sub(r"[\(\[][^\)\]]*[\)\]]", " ", text)
    text = " ".join(re.sub(r"[^\w]+", " ", text).split())
    return text[4:] if text.startswith("the ") else text


def similarity(a, b):
    a, b = mpd_norm(a), mpd_norm(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    ratio = difflib.SequenceMatcher(None, a, b).ratio()
    if min(len(a), len(b)) >= 4 and (a in b or b in a):
        ratio = max(ratio, 0.9)
    return ratio


def match_score(artist, album, cand):
    albumartist, track_artist, name = cand
    if albumartist or track_artist:
        who = max(similarity(artist, albumartist),
                  similarity(artist, track_artist))
    else:
        who = 0.5          # untagged artist: neither a hit nor a miss
    return 0.6 * similarity(album, name) + 0.4 * who


def mpd_albums(m):
    """Every (albumartist, artist, album) triple in the MPD database."""
    found, albumartist, artist = [], "", ""
    for key, value in m.send("list album group albumartist group artist"):
        if key == "AlbumArtist":
            albumartist = value
        elif key == "Artist":
            artist = value
        elif key == "Album" and value:
            found.append((albumartist, artist, value))
    return found


def mpd_songs(m, cand):
    """Songs of one candidate album, grouped by folder."""
    albumartist, artist, name = cand
    parts = [f"(Album == {mpd_quote(name)})"]
    if albumartist:
        parts.append(f"(AlbumArtist == {mpd_quote(albumartist)})")
    elif artist:
        parts.append(f"(Artist == {mpd_quote(artist)})")
    expr = "(" + " AND ".join(parts) + ")"
    songs, cur = [], None
    for key, value in m.send("find " + mpd_quote(expr)):
        if key == "file":
            cur = {"file": value}
            songs.append(cur)
        elif cur is not None:
            cur.setdefault(key, value)
    folders = {}
    for s in songs:
        folders.setdefault(os.path.dirname(s["file"]), []).append(s)
    return folders


def mpd_music_dir(m):
    try:
        for key, value in m.send("config"):
            if key == "music_directory":
                return value
    except MPDError:
        pass          # only local socket clients may ask for the config
    return os.environ.get("MPD_MUSIC_DIR", "")


def mpd_matches(m, artist, album):
    """Ranked list of albums (one per folder) that look like the wanted one."""
    scored = sorted(((match_score(artist, album, c), c)
                     for c in mpd_albums(m)), reverse=True)
    scored = [x for x in scored if x[0] >= MIN_MATCH][:MAX_CHOICES * 2]
    found = {}
    for score, cand in scored:
        for folder, songs in mpd_songs(m, cand).items():
            e = found.setdefault(folder, {"folder": folder, "score": score,
                                          "songs": {}})
            e["score"] = max(e["score"], score)
            for s in songs:
                e["songs"].setdefault(s["file"], s)
    return sorted(found.values(), key=lambda e: (-e["score"], e["folder"]))[
        :MAX_CHOICES]


def describe(entry, number, music_dir):
    songs = list(entry["songs"].values())
    first = songs[0]
    who = first.get("AlbumArtist") or first.get("Artist") or "?"
    exts = sorted({os.path.splitext(s["file"])[1].lstrip(".").upper()
                   for s in songs} - {""})
    path = os.path.join(music_dir, entry["folder"]) if music_dir \
        else entry["folder"]
    print(f"  {number}) {who} - {first.get('Album', '?')}  "
          f"[match {round(entry['score'] * 100)}%]")
    print(f"     Date: {first.get('Date', '-')}   "
          f"Genre: {first.get('Genre', '-')}   "
          f"Tracks: {len(songs)}   Format: {', '.join(exts) or '-'}")
    print(f"     Folder: {path or '(music root)'}")


def mpd_choose(m, artist, album):
    """Return the entry to play, or None (not found or cancelled)."""
    results = mpd_matches(m, artist, album)
    if not results:
        print(f"not found in the MPD database: {artist} - {album}")
        return None
    best = results[0]
    if best["score"] >= SURE_MATCH and (
            len(results) == 1 or results[1]["score"] < 0.8):
        return best
    music_dir = mpd_music_dir(m)
    print(f"No single exact match for {artist} - {album}. "
          "Closest in the MPD database:")
    for i, e in enumerate(results, 1):
        describe(e, i, music_dir)
    ans = input("Play which one? (number, Enter to cancel) ").strip()
    if ans.isdigit() and 1 <= int(ans) <= len(results):
        return results[int(ans) - 1]
    print("cancelled")
    return None


def song_order(s):
    def num(text):
        hit = re.match(r"\d+", text or "")
        return int(hit.group()) if hit else 0
    return (num(s.get("Disc")), num(s.get("Track")), s["file"])


def search_and_play(artist, album):
    """Find the album in MPD (fuzzy), replace the queue with it and play."""
    m = mpd_connect()
    if not m:
        print(MPD_DOWN)
        return False
    try:
        entry = mpd_choose(m, artist, album)
        if not entry:
            return False
        songs = sorted(entry["songs"].values(), key=song_order)
        m.send("\n".join(
            ["command_list_begin", "clear"]
            + [f"add {mpd_quote(s['file'])}" for s in songs]
            + ["play", "command_list_end"]))
        print(f"playing in MPD: {entry['folder'] or '(music root)'} "
              f"({len(songs)} tracks; the queue was replaced)")
        return True
    except (MPDError, OSError) as e:
        print(f"MPD error: {e}")
        return False
    finally:
        m.close()


def play_logged(r):
    """Play a logged row. Only digital albums are searched in MPD."""
    if r["format"] != "digital":
        print(f"{r['artist']} - {r['album']} is logged as {r['format']}; "
              "only digital albums are searched in MPD")
        return
    if not mpd_running():
        print(MPD_DOWN)
        return
    search_and_play(r["artist"], r["album"])


# ---------- input ----------

def ask(label, default="", check=None):
    while True:
        shown = f" [{default}]" if default else ""
        val = clean(input(f"{label}{shown}: ")) or default
        err = check(val) if check else None
        if not err:
            return val
        print(err)


def confirm(question, default):
    """Yes/no question; Enter gives the default."""
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        ans = input(f"{question} {hint} ").strip().lower()
        if not ans:
            return default
        if ans in ("y", "yes"):
            return True
        if ans in ("n", "no"):
            return False
        print("type y or n")


def optional(label, default=""):
    """Optional field: Enter keeps the current value, "-" clears it."""
    val = ask(label, default)
    return "" if val == "-" else val


def need(val):
    return None if val else "required"


def yes_no(val):
    return None if val.lower() in ("y", "n") else "type y or n"


def check_year(val):
    limit = date.today().year + 1
    if val.isdigit() and 1000 <= int(val) <= limit:
        return None
    return f"enter a year between 1000 and {limit}"


def check_year_optional(val):
    if val in ("", "-"):
        return None
    return check_year(val)


def ask_year(current):
    """Optional year: Enter keeps the current value, "-" clears it."""
    val = ask("Year (optional)", current, check_year_optional)
    return "" if val == "-" else val


def check_date(val):
    try:
        datetime.strptime(val, "%Y-%m-%d")
    except ValueError:
        return "use YYYY-MM-DD"
    return None


def check_format(val):
    if normalize_format(val):
        return None
    return "type digital (d), vinyl (v), CD (cd) or cassette (k)"


def ask_listen(default=""):
    val = ask("Listen: [f]irst or [l]ast", default[:1],
              lambda v: None if v.lower() in ("f", "l", "first", "last")
              else "type f or l")
    return "first" if val.lower().startswith("f") else "last"


def ask_favorite(current):
    fav = ask("Favorite? [y/n]", "y" if current == "yes" else "n", yes_no)
    return "yes" if fav.lower() == "y" else "no"


def ask_format(current):
    fmt = ask("Format: [d]igital, [v]inyl, [cd], [k] cassette",
              current or DEFAULT_FORMAT, check_format)
    return normalize_format(fmt)


def ask_genres(current):
    return parse_tags(
        optional("Genres, comma-separated (optional)", current), lower=True)


def prompt_details(cur):
    """Ask every album-level field, using the values in `cur` as defaults."""
    return {
        "year": ask_year(cur["year"]),
        "favorite": ask_favorite(cur["favorite"]),
        "format": ask_format(cur["format"]),
        "genre": ask_genres(cur["genre"]),
        "country": prompt_countries(cur["country"]),
    }


def revise_details(cur):
    """Repeat listen: offer to change each saved field.

    Artist, album and year are not asked; they are corrected in the .tsv file.
    """
    d = {k: cur[k] for k in DETAIL_FIELDS}

    def change(label, shown):
        return confirm(f"{label}: {shown or '-'}. Change it?", False)

    if change("Favorite", cur["favorite"]):
        d["favorite"] = ask_favorite(cur["favorite"])
    if change("Format", cur["format"]):
        d["format"] = ask_format(cur["format"])
    if change("Genres", cur["genre"]):
        d["genre"] = ask_genres(cur["genre"])
    if change("Countries", country_names(cur["country"])):
        d["country"] = prompt_countries(cur["country"])
    return d


def show_logged(group):
    """Tell the user an album is already logged and print its details."""
    base = first_of(group)
    dates = sorted(x["date"] for x in group)
    n = len(group)
    print(f"{base['artist']} - {base['album']}: already logged {n} "
          f"time{'s' if n != 1 else ''} (first {dates[0]}, last {dates[-1]}). "
          "Saved details:")
    shown = (
        ("Year", base["year"]),
        ("Favorite", base["favorite"]),
        ("Format", base["format"]),
        ("Genres", base["genre"]),
        ("Countries", country_names(base["country"])),
    )
    for label, value in shown:
        print(f"  {label + ':':<11}{value or '-'}")


def blank_entry(artist="", album=""):
    return {"id": 0, "date": date.today().isoformat(), "artist": artist,
            "album": album, "year": "", "listen": "", "favorite": "no",
            "format": "", "genre": "", "country": ""}


def log_listen(rows, artist="", album=""):
    """Log one listen and append it to `rows`.

    With no artist and album given (albumlog add), fzf offers the albums
    already logged. A repeat listen shows the saved details, offers to change
    each one, and uses today's date. Changed details are copied to every
    entry of that album.
    """
    group = None
    if not artist and not album:
        group = pick_logged(rows)
    if group is None:
        artist = ask("Artist", artist, need)
        album = ask("Album", album, need)
        group = album_entries(rows, (artist.casefold(), album.casefold()))

    entry = blank_entry(artist, album)
    if group:
        base = first_of(group)
        entry["artist"], entry["album"] = base["artist"], base["album"]
        show_logged(group)
        entry.update(revise_details(base))
        entry["listen"] = "last"
        print(f"logging it for the {ordinal(len(group) + 1)} time "
              f"on {entry['date']}")
    else:
        entry["listen"] = ask_listen()
        entry.update(prompt_details(entry))
        entry["date"] = ask("Date YYYY-MM-DD", entry["date"], check_date)

    entry["id"] = len(rows) + 1
    for x in group:
        x.update({k: entry[k] for k in DETAIL_FIELDS})
    rows.append(entry)
    return entry


# ---------- entry commands ----------

def cmd_add(args):
    rows = load()
    entry = log_listen(rows)
    save(rows)
    n = len(album_entries(rows, album_key(entry)))
    extra = f" ({ordinal(n)} time)" if n > 1 else ""
    print(f"added #{entry['id']}: {entry['artist']} - {entry['album']}{extra}")


def cmd_edit(args):
    rows = load()
    r = find(rows, args.id)
    group = album_entries(rows, album_key(r))

    new = {}
    new["artist"] = ask("Artist", r["artist"], need)
    new["album"] = ask("Album", r["album"], need)
    listen = ask_listen(r["listen"])
    new.update(prompt_details(r))
    when = ask("Date of this entry YYYY-MM-DD", r["date"], check_date)

    for x in group:          # album-level changes apply to every entry
        x.update(new)
    r["listen"], r["date"] = listen, when
    save(rows)
    extra = f" (details applied to all {len(group)} entries)" if len(group) > 1 else ""
    print(f"updated #{r['id']}{extra}")


def cmd_fav(args):
    rows = load()
    r = find(rows, args.id)
    value = "no" if r["favorite"] == "yes" else "yes"
    for x in album_entries(rows, album_key(r)):
        x["favorite"] = value
    save(rows)
    state = "marked as favorite" if value == "yes" else "unmarked"
    print(f"#{r['id']} {r['artist']} - {r['album']} {state}")


def cmd_rm(args):
    rows = load()
    r = find(rows, args.id)
    group = album_entries(rows, album_key(r))
    targets = [r]
    if len(group) > 1:
        ans = ask(f"{r['artist']} - {r['album']} has {len(group)} entries. "
                  f"Remove only #{r['id']} (o), all {len(group)} (a), "
                  "or cancel (c)", "c",
                  lambda v: None if v.lower() in ("o", "a", "c")
                  else "type o, a or c").lower()
        if ans == "c":
            sys.exit("cancelled")
        if ans == "a":
            targets = group
    elif input(f"Remove #{r['id']} {r['artist']} - {r['album']}? [y/N] "
               ).lower() != "y":
        sys.exit("cancelled")
    gone = {id(x) for x in targets}
    save([x for x in rows if id(x) not in gone])
    print(f"removed {len(targets)} entr{'y' if len(targets) == 1 else 'ies'} "
          "(ids after the removed ones have shifted down)")


# ---------- play commands (log) ----------

def cmd_play(args):
    rows = with_counts(load())
    if args.what == "pick":
        if not mpd_running():
            sys.exit(MPD_DOWN)
        pool = [r for r in representatives(rows) if r["format"] == "digital"]
        if args.fav:
            pool = [r for r in pool if r["favorite"] == "yes"]
        if not pool:
            sys.exit("no digital " + ("favorite " if args.fav else "")
                     + "albums to pick from")
        r = random.choice(pool)
        table([cells(r)], HEADER, RIGHT)
        search_and_play(r["artist"], r["album"])
        return
    if args.fav:
        sys.exit("'fav' only works with: albumlog play pick fav")
    if not args.what.isdigit():
        sys.exit("use: albumlog play ID | albumlog play pick [fav]")
    r = find(rows, int(args.what))
    if r["format"] != "digital":
        sys.exit(f"{r['artist']} - {r['album']} is logged as {r['format']}; "
                 "only digital albums are searched in MPD")
    if not mpd_running():
        sys.exit(MPD_DOWN)
    search_and_play(r["artist"], r["album"])


def play_from_list(rows, text):
    """The l key in the list: play one of the rows by its # number."""
    if not text:
        text = input("Play which #? ").strip()
    if not text.isdigit():
        print("type the # number of an album, for example: l 12")
        return
    r = next((x for x in rows if x["id"] == int(text)), None)
    if not r:
        print(f"no row with # {text} in this view")
        return
    play_logged(r)       # checks the format first, then whether MPD runs


# ---------- wishlist commands ----------

def cmd_wish_add(args):
    wishes = wload()
    logged = load()
    artist = ask("Artist", "", need)
    album = ask("Album", "", need)
    probe = {"artist": artist, "album": album}

    if any(album_key(w) == album_key(probe) for w in wishes):
        sys.exit("already on the wishlist")
    seen = [r for r in logged if album_key(r) == album_key(probe)]
    if seen:
        print(f"already in your log (last on {max(r['date'] for r in seen)})")
        if input("Add to the wishlist anyway? [y/N] ").lower() != "y":
            sys.exit("cancelled")

    prio = ask("Priority? [y/n]", "n", yes_no)
    entry = {"id": len(wishes) + 1, "added": date.today().isoformat(),
             "artist": artist, "album": album,
             "priority": "yes" if prio.lower() == "y" else "no"}
    wishes.append(entry)
    wsave(wishes)
    print(f"added to wishlist #{entry['id']}: {artist} - {album}")


def cmd_wish_edit(args):
    wishes = wload()
    r = find(wishes, args.id)
    r["artist"] = ask("Artist", r["artist"], need)
    r["album"] = ask("Album", r["album"], need)
    prio = ask("Priority? [y/n]", "y" if r["priority"] == "yes" else "n",
               yes_no)
    r["priority"] = "yes" if prio.lower() == "y" else "no"
    wsave(wishes)
    print(f"updated wishlist #{r['id']}")


def cmd_wish_star(args):
    wishes = wload()
    r = find(wishes, args.id)
    r["priority"] = "no" if r["priority"] == "yes" else "yes"
    wsave(wishes)
    state = "marked as priority" if r["priority"] == "yes" else "unmarked"
    print(f"wishlist #{r['id']} {r['artist']} - {r['album']} {state}")


def cmd_wish_rm(args):
    wishes = wload()
    r = find(wishes, args.id)
    if input(f"Remove wishlist #{r['id']} {r['artist']} - {r['album']}? [y/N] ").lower() != "y":
        sys.exit("cancelled")
    wishes.remove(r)
    wsave(wishes)
    print("removed (ids after this one have shifted down by one)")


def cmd_wish_done(args):
    wishes = wload()
    w = find(wishes, args.id)
    rows = load()
    entry = log_listen(rows, w["artist"], w["album"])
    save(rows)              # the log is saved first, so nothing can be lost
    wishes.remove(w)
    wsave(wishes)
    print(f"logged #{entry['id']}: {entry['artist']} - {entry['album']} "
          "(removed from the wishlist)")


def cmd_wish_pick(args):
    wishes = wload()
    if args.priority:
        wishes = [r for r in wishes if r["priority"] == "yes"]
    if not wishes:
        sys.exit("nothing to pick from (add one with: albumlog wish add)")
    w = random.choice(wishes)
    table([wish_cells(w)], WISH_HEADER, WISH_RIGHT)
    # No MPD running (or no terminal): no question is asked.
    if sys.stdin.isatty() and mpd_running() and confirm(
            "Search and play it in MPD?", False):
        search_and_play(w["artist"], w["album"])


def cmd_wish_play(args):
    wishes = wload()
    w = find(wishes, args.id)
    if not mpd_running():
        sys.exit("wish play will not work: no MPD service is running on "
                 "this machine")
    table([wish_cells(w)], WISH_HEADER, WISH_RIGHT)
    search_and_play(w["artist"], w["album"])


def cmd_wish_list(args):
    wishes = wload()
    if args.priority:
        wishes = [r for r in wishes if r["priority"] == "yes"]
    if args.search:
        q = args.search.lower()
        wishes = [r for r in wishes
                  if q in " ".join((r["artist"], r["album"])).lower()]
    if not wishes:
        sys.exit("no wishlist entries (add one with: albumlog wish add)")
    wishes = sorted(wishes, key=WISH_SORTS[args.sort], reverse=args.reverse)
    table([wish_cells(r) for r in wishes], WISH_HEADER, WISH_RIGHT)
    print(f"{len(wishes)} albums · sorted by {args.sort}")


# ---------- list ----------

def ordered(rows, key, reverse):
    return sorted(rows, key=SORTS[key], reverse=(key in DESC) != reverse)


def cmd_list(args):
    rows = with_counts(load())
    if not args.all:
        rows = representatives(rows)   # one row per album: its first entry
    if args.favorites:
        rows = [r for r in rows if r["favorite"] == "yes"]
    if args.listen:
        rows = [r for r in rows if r["listen"] == args.listen]
    if args.format:
        rows = [r for r in rows if r["format"] == args.format]
    if args.genre:
        rows = [r for r in rows if has_tag(r["genre"], args.genre)]
    if args.country:
        code = resolve_country(args.country)
        if not code:
            sys.exit(f"unknown country: {args.country}")
        rows = [r for r in rows if has_tag(r["country"], code)]
    if args.search:
        q = args.search.lower()
        rows = [r for r in rows
                if q in " ".join((r["artist"], r["album"], r["year"],
                                  r["format"], r["genre"], r["country"],
                                  country_names(r["country"]))).lower()]
    if not rows:
        sys.exit("no entries (add one with: albumlog add)")

    unit = "entries" if args.all else "albums"
    interactive = sys.stdin.isatty() and sys.stdout.isatty() and not args.no_page
    key, reverse, page = args.sort, args.reverse, 0
    size = args.limit or max(5, shutil.get_terminal_size((80, 24)).lines - 9)
    keys = {"d": "date", "f": "fav", "a": "artist", "b": "album",
            "y": "year", "t": "times"}

    while True:
        rows_sorted = ordered(rows, key, reverse)
        measure = [cells(r) for r in rows_sorted]
        if not interactive:
            table(measure, HEADER, RIGHT)
            return
        pages = max(1, -(-len(rows_sorted) // size))
        page = min(page, pages - 1)
        chunk = measure[page * size:(page + 1) * size]
        direction = "descending" if (key in DESC) != reverse else "ascending"
        print(f"\n{len(rows_sorted)} {unit} · sorted by {key} ({direction}) · "
              f"page {page + 1}/{pages}")
        table(chunk, HEADER, RIGHT, measure=measure)
        try:
            cmd = input("[n]ext [p]rev [d]ate [f]av [a]rtist [b]album [y]ear "
                        "[t]imes p[l]ay [r]everse [q]uit > ").strip().lower()
        except EOFError:
            return
        if cmd in ("q", "quit"):
            return
        if cmd in ("", "n"):
            page = min(page + 1, pages - 1)
        elif cmd == "p":
            page = max(page - 1, 0)
        elif cmd == "r":
            reverse, page = not reverse, 0
        elif cmd in keys:
            key, reverse, page = keys[cmd], False, 0
        elif cmd.split()[0] == "l":
            words = cmd.split()
            play_from_list(rows, words[1] if len(words) > 1 else "")


# ---------- summaries ----------

def emit(records, header, right, sort, reverse, desc):
    """records: list of (cells, sort_keys). Prints a sorted boxed table."""
    if not records:
        sys.exit("no entries (add one with: albumlog add)")
    records = sorted(records, key=lambda x: x[1][sort],
                     reverse=(sort in desc) != reverse)
    table([c for c, _ in records], header, right)
    print(f"{len(records)} rows · sorted by {sort}")


def stats(group):
    """Distinct albums, listens and favorite albums for a list of entries."""
    albums = {album_key(r) for r in group}
    favs = {album_key(r) for r in group if r["favorite"] == "yes"}
    return len(albums), len(group), len(favs)


def cmd_artists(args):
    groups = {}
    for r in load():
        groups.setdefault(r["artist"].casefold(), []).append(r)
    records = []
    for group in groups.values():
        name = group[0]["artist"]
        albums, listens, favs = stats(group)
        dates = [r["date"] for r in group]
        genres = parse_tags(", ".join(r["genre"] for r in group if r["genre"]))
        records.append(((name, str(albums), str(listens), str(favs),
                         min(dates), max(dates), genres),
                        {"name": name.casefold(), "albums": albums,
                         "fav": favs, "recent": max(dates)}))
    emit(records, ("Artist", "Albums", "Listens", HEART, "First", "Last", "Genres"),
         (1, 2, 3), args.sort, args.reverse, {"albums", "fav", "recent"})


def cmd_years(args):
    groups = {}
    for r in load():
        year = r["date"][:4] if args.listened else (r["year"] or "?")
        groups.setdefault(year, []).append(r)
    records = []
    for year, group in groups.items():
        albums, listens, favs = stats(group)
        records.append(((year, str(albums), str(listens), str(favs)),
                        {"year": int(year) if year.isdigit() else 0,
                         "albums": albums, "fav": favs}))
    label = "Listened" if args.listened else "Year"
    emit(records, (label, "Albums", "Listens", HEART), (1, 2, 3),
         args.sort, args.reverse, {"year", "albums", "fav"})


def cmd_tags(args):
    field = args.kind
    groups, names = {}, {}
    for r in load():
        for t in tags_of(r[field]):
            groups.setdefault(t.casefold(), []).append(r)
            names.setdefault(t.casefold(), t)
    records = []
    for k, group in groups.items():
        albums, listens, favs = stats(group)
        shown = country_label(names[k].upper()) if field == "country" else names[k]
        records.append(((shown, str(albums), str(listens), str(favs)),
                        {"name": k, "albums": albums, "fav": favs}))
    if not records:
        sys.exit(f"no {field} tags yet")
    emit(records, (field.capitalize(), "Albums", "Listens", HEART), (1, 2, 3),
         args.sort, args.reverse, {"albums", "fav"})


def top_tag(rows, field):
    """Most common tag, counted once per distinct album."""
    counts, names, seen = {}, {}, set()
    for r in rows:
        if album_key(r) in seen:
            continue
        seen.add(album_key(r))
        for t in tags_of(r[field]):
            counts[t.casefold()] = counts.get(t.casefold(), 0) + 1
            names.setdefault(t.casefold(), t)
    if not counts:
        return "-"
    k = max(counts, key=lambda x: (counts[x], x))
    shown = country_label(names[k].upper()) if field == "country" else names[k]
    return f"{shown} ({counts[k]})"


def format_counts(rows):
    """Distinct albums per format, in a fixed order."""
    parts = []
    for fmt in FORMATS:
        n = len({album_key(r) for r in rows if r["format"] == fmt})
        if n:
            parts.append(f"{fmt} {n}")
    return ", ".join(parts) or "-"


def most_logged(rows):
    counts, names = {}, {}
    for r in rows:
        k = album_key(r)
        counts[k] = counts.get(k, 0) + 1
        names.setdefault(k, f"{r['artist']} - {r['album']}")
    if not counts:
        return "-"
    k = max(counts, key=lambda x: (counts[x], x))
    return f"{names[k]} ({counts[k]})"


def cmd_stats(args):
    rows, wishes = load(), wload()
    albums = {album_key(r) for r in rows}
    artists = {r["artist"].casefold() for r in rows}
    favs = {album_key(r) for r in rows if r["favorite"] == "yes"}
    dates = [r["date"] for r in rows]

    table([
        ("Listens logged", str(len(rows))),
        ("Distinct albums", str(len(albums))),
        ("Artists", str(len(artists))),
        (f"Favorite albums {HEART}", str(len(favs))),
        ("First listens", str(sum(r["listen"] == "first" for r in rows))),
        ("Last listens", str(sum(r["listen"] == "last" for r in rows))),
        ("Albums per format", format_counts(rows)),
        ("Most logged album", most_logged(rows)),
        ("Earliest entry", min(dates) if dates else "-"),
        ("Latest entry", max(dates) if dates else "-"),
        ("Top genre", top_tag(rows, "genre")),
        ("Top country", top_tag(rows, "country")),
    ], ("Log", "Total"), right=(1,))

    print()
    table([
        ("Albums waiting", str(len(wishes))),
        (f"Priority albums {STAR}", str(sum(w["priority"] == "yes" for w in wishes))),
        ("Oldest waiting", min((w["added"] for w in wishes), default="-")),
        ("Also in your log", str(sum(album_key(w) in albums for w in wishes))),
    ], ("Wishlist", "Total"), right=(1,))


def main():
    p = argparse.ArgumentParser(
        prog="albumlog",
        usage="albumlog [add | list | artists | years | tags | stats | fav ID | "
              "edit ID | rm ID | play ID|pick | wish ...]",
        description="A small offline log of the albums you listen to, "
                    "with a wishlist of albums you plan to hear.",
        epilog=HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = p.add_subparsers(dest="cmd", metavar="command")

    sub.add_parser("add", help="log an album (new or already logged)"
                   ).set_defaults(func=cmd_add)

    ls = sub.add_parser("list", help="browse albums (default)")
    ls.add_argument("-s", "--sort", choices=sorted(SORTS), default="date",
                    help="sort order (default: date, newest first; "
                         "times = most logged first)")
    ls.add_argument("-r", "--reverse", action="store_true",
                    help="reverse the sort order")
    ls.add_argument("-a", "--all", action="store_true",
                    help="show every entry instead of one row per album")
    ls.add_argument("-f", "--favorites", action="store_true",
                    help="favorites only")
    ls.add_argument("-l", "--listen", choices=["first", "last"],
                    help="only first or only last listens")
    ls.add_argument("-F", "--format", type=format_arg, metavar="FORMAT",
                    help="only this format: digital, vinyl, CD or cassette")
    ls.add_argument("-t", "--genre", metavar="GENRE",
                    help="only entries with this genre tag")
    ls.add_argument("-c", "--country", metavar="COUNTRY",
                    help="only entries with this country (code or name)")
    ls.add_argument("-g", "--search", metavar="TEXT",
                    help="search artist, album, year, format and tags")
    ls.add_argument("-n", "--limit", type=int, metavar="N",
                    help="rows per page (default: fits the terminal)")
    ls.add_argument("--no-page", action="store_true",
                    help="print everything once, without navigation")
    ls.set_defaults(func=cmd_list)

    ar = sub.add_parser("artists", help="summary per artist")
    ar.add_argument("-s", "--sort", default="name",
                    choices=["name", "albums", "fav", "recent"],
                    help="sort order (default: name)")
    ar.add_argument("-r", "--reverse", action="store_true",
                    help="reverse the sort order")
    ar.set_defaults(func=cmd_artists)

    yr = sub.add_parser("years", help="summary per year")
    yr.add_argument("-s", "--sort", default="year",
                    choices=["year", "albums", "fav"],
                    help="sort order (default: year, newest first)")
    yr.add_argument("-r", "--reverse", action="store_true",
                    help="reverse the sort order")
    yr.add_argument("--listened", action="store_true",
                    help="group by the year you listened, not the release year")
    yr.set_defaults(func=cmd_years)

    tg = sub.add_parser("tags", help="summary per genre, country or format")
    tg.add_argument("kind", nargs="?", choices=["genre", "country", "format"],
                    default="genre")
    tg.add_argument("-s", "--sort", default="albums",
                    choices=["name", "albums", "fav"],
                    help="sort order (default: albums, most first)")
    tg.add_argument("-r", "--reverse", action="store_true",
                    help="reverse the sort order")
    tg.set_defaults(func=cmd_tags)

    sub.add_parser("stats", help="totals for the log and the wishlist"
                   ).set_defaults(func=cmd_stats)

    for name, func, text in (("fav", cmd_fav, "toggle the favorite heart"),
                             ("edit", cmd_edit, "edit an entry"),
                             ("rm", cmd_rm, "remove an entry")):
        s = sub.add_parser(name, help=text)
        s.add_argument("id", type=int, metavar="ID")
        s.set_defaults(func=func)

    pl = sub.add_parser("play", help="search and play a digital album in MPD")
    pl.add_argument("what", metavar="ID|pick",
                    help="a # number, or pick for a random album")
    pl.add_argument("fav", nargs="?", choices=["fav"],
                    help="with pick: only favorite albums")
    pl.set_defaults(func=cmd_play)

    wp = sub.add_parser("wish", help="the wishlist of albums to listen to")
    wsub = wp.add_subparsers(dest="wcmd", metavar="wish command")
    wsub.add_parser("add", help="add an album").set_defaults(func=cmd_wish_add)
    wl = wsub.add_parser("list", help="show the wishlist (default)")
    wl.add_argument("-s", "--sort", choices=sorted(WISH_SORTS), default="added",
                    help="sort order (default: added, oldest first)")
    wl.add_argument("-p", "--priority", action="store_true",
                    help="priority albums only")
    wl.add_argument("-r", "--reverse", action="store_true",
                    help="reverse the sort order")
    wl.add_argument("-g", "--search", metavar="TEXT",
                    help="search artist and album")
    wl.set_defaults(func=cmd_wish_list)
    wk = wsub.add_parser("pick", help="pick a random album (offers MPD play)")
    wk.add_argument("-p", "--priority", action="store_true",
                    help="pick only among priority albums")
    wk.set_defaults(func=cmd_wish_pick)
    for name, func, text in (("edit", cmd_wish_edit, "edit a wishlist entry"),
                             ("star", cmd_wish_star, "toggle the priority star"),
                             ("rm", cmd_wish_rm, "remove a wishlist entry"),
                             ("done", cmd_wish_done,
                              "move an entry into the log"),
                             ("play", cmd_wish_play,
                              "search and play an entry in MPD")):
        s = wsub.add_parser(name, help=text)
        s.add_argument("id", type=int, metavar="ID")
        s.set_defaults(func=func)

    argv = sys.argv[1:]
    if argv and argv[0] == "--stats":
        argv[0] = "stats"
    if not argv or (argv[0] not in COMMANDS and argv[0] not in ("-h", "--help")):
        argv.insert(0, "list")
    if argv[0] == "wish" and (len(argv) == 1 or (
            argv[1] not in WISH_COMMANDS and argv[1] not in ("-h", "--help"))):
        argv.insert(1, "list")
    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        pass
    except (KeyboardInterrupt, EOFError):
        sys.exit(130)
