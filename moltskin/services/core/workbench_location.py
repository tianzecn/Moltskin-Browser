"""Look up a public address in local MaxMind MMDB files without network access."""

from __future__ import annotations

from ipaddress import IPv4Address, IPv6Address, ip_address
import os
from pathlib import Path

from platformdirs import user_cache_dir

from . import config


def public_address(value: str) -> str:
    address = ip_address(value)
    if (not address.is_global or address.is_multicast or address.is_reserved
            or isinstance(address, IPv6Address) and (address.is_site_local or address.scope_id or address.ipv4_mapped)):
        raise ValueError("请输入公网 IPv4 或 IPv6 单播地址。")
    return str(address)


def _mapping(value):
    return value if isinstance(value, dict) else {}


# Languages MaxMind databases carry place names in, keyed by interface language.
MMDB_NAME_LANGS = {"zh-CN": "zh-CN", "en": "en", "de": "de", "es": "es", "fr": "fr", "ja": "ja", "pt": "pt-BR", "ru": "ru"}


def _name(value, lang: str):
    if isinstance(value, str):
        return value
    names = _mapping(_mapping(value).get("names"))
    return names.get(MMDB_NAME_LANGS.get(lang, "en")) or names.get("en")


def _location(record, lang: str) -> dict[str, str]:
    record = _mapping(record)
    location = _mapping(record.get("location")) or record
    divisions = record.get("subdivisions")
    region = divisions[0] if isinstance(divisions, list) and divisions else record.get("state1_name")
    fields = {
        "country": _mapping(record.get("country")).get("iso_code") or record.get("country_code"),
        "region": _name(region, lang),
        "city": _name(record.get("city"), lang) or record.get("city_name"),
        "postal": _mapping(record.get("postal")).get("code") or record.get("postcode"),
        "timezone": location.get("time_zone") or location.get("timezone"),
    }
    result = {key: text for key, text in fields.items() if isinstance(text, str) and text}
    lat, lon = location.get("latitude"), location.get("longitude")
    if type(lat) in (float, int) and type(lon) in (float, int) and -90 <= lat <= 90 and -180 <= lon <= 180:
        result["loc"] = f"{lat},{lon}"
    return result


def mmdb_directories() -> list[Path]:
    dirs: list[Path] = []
    custom = os.environ.get("MOLTSKIN_GEOIP_DIR", "").strip()
    if custom:
        dirs.append(Path(custom).expanduser())
    dirs.append(config.DATA_DIR / "geoip")
    dirs.append(Path(user_cache_dir("moltskin")) / "geoip" / "mmdb")
    return dirs


def lookup(address: str, lang: str) -> dict[str, str]:
    """Location of a public address, with place names in the given interface language when the database has them."""
    try:
        import maxminddb
    except ImportError:
        return {}
    family = "ipv4" if isinstance(ip_address(address), IPv4Address) else "ipv6"
    for directory in mmdb_directories():
        if not directory.is_dir():
            continue
        for suffix in ("combined", family):
            for path in sorted(directory.glob(f"*-{suffix}.mmdb")):
                try:
                    if path.is_file():
                        with maxminddb.open_database(str(path)) as reader:
                            result = _location(reader.get(address), lang)
                        if result:
                            return result
                except (OSError, ValueError, maxminddb.InvalidDatabaseError):
                    continue
        for path in sorted(directory.glob("GeoLite2-*.mmdb")):
            try:
                if path.is_file():
                    with maxminddb.open_database(str(path)) as reader:
                        result = _location(reader.get(address), lang)
                    if result:
                        return result
            except (OSError, ValueError, maxminddb.InvalidDatabaseError):
                continue
    return {}
