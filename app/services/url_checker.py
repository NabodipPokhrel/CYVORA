"""Parse URLs without contacting their destinations; prevent local-address checks."""
from dataclasses import dataclass
import ipaddress
import re
from urllib.parse import urlsplit

import idna

SHORTENERS = {"bit.ly","tinyurl.com","t.co","rebrand.ly","cutt.ly","is.gd","ow.ly","shorturl.at"}
LOCAL_SUFFIXES = (".localhost", ".local", ".internal", ".home.arpa", ".test", ".invalid", ".example", ".onion")


@dataclass(frozen=True)
class Target:
    scheme: str
    host: str
    port: int
    inferred: bool
    userinfo: bool
    query_count: int
    path_length: int
    is_ip: bool


def public_ip(address):
    try:
        ip = ipaddress.ip_address(address)
        if getattr(ip, "ipv4_mapped", None):
            return public_ip(str(ip.ipv4_mapped))
        return ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_link_local or ip.is_private or ip.is_unspecified)
    except ValueError:
        return False


def public_hostname(host):
    try:
        ipaddress.ip_address(host)
        return public_ip(host)
    except ValueError:
        pass
    return bool("." in host and host != "localhost" and not host.endswith(LOCAL_SUFFIXES)
                and not re.fullmatch(r"[0-9.]+", host)
                and not re.fullmatch(r"0x[0-9a-f]+", host, re.I))


def parse_target(value):
    value = value.strip()
    if not value or len(value) > 2048 or any(ord(c) < 33 or ord(c)==127 for c in value):
        raise ValueError("Enter one HTTP or HTTPS website URL without spaces or control characters.")
    inferred = "://" not in value
    # Scheme-less URLs may contain an explicit port, but not a different URI scheme.
    if inferred and re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:(?!\d)", value):
        raise ValueError("Only HTTP and HTTPS websites are supported.")
    try:
        parsed = urlsplit(("https://" if inferred else "") + value)
        if parsed.scheme not in ("http","https") or not parsed.hostname:
            raise ValueError()
        host = parsed.hostname.rstrip(".").lower()
        if "%" in host or "\\" in value:
            raise ValueError()
        try:
            ipaddress.ip_address(host)
            is_ip = True
        except ValueError:
            host = idna.encode(host, uts46=True, std3_rules=True).decode("ascii")
            is_ip = False
        if len(host) > 253:
            raise ValueError()
        port = parsed.port if parsed.port is not None else (443 if parsed.scheme == "https" else 80)
        if not 1 <= port <= 65535:
            raise ValueError()
        return Target(parsed.scheme, host, port, inferred, parsed.username is not None or parsed.password is not None,
                      len(parsed.query.split("&")) if parsed.query else 0, len(parsed.path), is_ip)
    except (ValueError, UnicodeError, idna.IDNAError):
        raise ValueError("Enter a valid HTTP or HTTPS URL or public domain.") from None


def static_url_signals(target):
    signals = []
    def add(key,title,reason,weight):
        signals.append({"key":key,"title":title,"reason":reason,"weight":weight})
    if not public_hostname(target.host):
        add("private_target","Non-public or local destination","Private, loopback, special-use and local destinations are not checked.",35)
    if target.scheme == "http":
        add("http","Unencrypted URL","This URL uses HTTP rather than HTTPS; information may be exposed in transit.",18)
    if target.userinfo:
        add("userinfo","Unusual URL credentials","The URL includes user-information before the host, which can obscure the actual destination.",38)
    if target.is_ip:
        add("ip_host","IP address instead of a domain","A numeric IP address can obscure a service's familiar domain name.",22)
    if target.host in SHORTENERS or any(target.host.endswith("."+x) for x in SHORTENERS):
        add("shortener","Shortened link","The destination is hidden behind a shortening service; this scanner does not follow redirects.",23)
    if any(label.startswith("xn--") for label in target.host.split(".")):
        add("idn","Internationalized domain","Some characters may resemble familiar domains. Internationalized names can also be legitimate.",12)
    if target.port != (443 if target.scheme=="https" else 80):
        add("port","Non-standard web port","An unusual port is present. No connection will be made to that port.",18)
    if len(target.host.split(".")) >= 6 or target.path_length > 240 or target.query_count > 8:
        add("complex","Complex-looking URL","Numerous subdomains or long URL components can make the destination hard to assess.",12)
    return signals
