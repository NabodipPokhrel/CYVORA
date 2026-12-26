"""Bounded DNS, public-IP-pinned TLS and fixed registry RDAP lookups.
No arbitrary webpage request, no redirects, no port scanning.
"""
import datetime as dt
import ipaddress
import json
import socket
import ssl
import threading
from urllib.parse import quote
from concurrent.futures import ThreadPoolExecutor

import dns.resolver
import httpx

from app.services.url_checker import public_ip, public_hostname, parse_target, static_url_signals

NETWORK_SLOTS = threading.BoundedSemaphore(5)
# Official Verisign registry endpoints. Other TLDs return Not supported.
RDAP_BASES = {"com":"https://rdap.verisign.com/com/v1/domain/", "net":"https://rdap.verisign.com/net/v1/domain/"}


def resolve_records(host, kind):
    resolver = dns.resolver.Resolver()
    resolver.timeout = 0.8
    resolver.lifetime = 1.3
    return resolver.resolve(host + ".", kind, search=False)


def query_addresses(host):
    if not public_hostname(host):
        return "blocked", []
    try:
        address = str(ipaddress.ip_address(host))
        return ("ok", [address]) if public_ip(address) else ("blocked", [])
    except ValueError:
        pass
    addresses = []
    statuses = []
    for kind in ("A","AAAA"):
        try:
            response = resolve_records(host, kind)
            addresses.extend(str(record.address) for record in response)
            statuses.append("ok")
        except dns.resolver.NXDOMAIN:
            statuses.append("nxdomain")
        except dns.resolver.NoAnswer:
            statuses.append("no_answer")
        except (dns.exception.DNSException, OSError):
            statuses.append("unavailable")
    if addresses:
        if not all(public_ip(ip) for ip in addresses):
            return "blocked", []
        # IPv4 first for common local connectivity; a single pinned address is used.
        return "ok", sorted(set(addresses), key=lambda x: (ipaddress.ip_address(x).version,x))[:8]
    if "nxdomain" in statuses:
        return "nxdomain", []
    if "unavailable" in statuses:
        return "unavailable", []
    return "no_answer", []


def lookup_mx(domain):
    if not public_hostname(domain):
        return {"status":"blocked","message":"Local or special-use email domains are not queried."}
    if not NETWORK_SLOTS.acquire(blocking=False):
        return {"status":"unavailable","message":"DNS check busy; try later."}
    try:
        try:
            records = resolve_records(domain, "MX")
            if any(str(r.exchange) == "." for r in records):
                return {"status":"null_mx","message":"Domain explicitly declares no incoming mail."}
            return {"status":"ok","message":"DNS mail exchange record found."}
        except dns.resolver.NXDOMAIN:
            return {"status":"nxdomain","message":"DNS reports that the domain does not exist."}
        except dns.resolver.NoAnswer:
            return {"status":"no_answer","message":"No explicit MX record; address-record fallback may exist."}
        except (dns.exception.DNSException,OSError):
            return {"status":"unavailable","message":"DNS could not be checked; no conclusion drawn."}
    finally:
        NETWORK_SLOTS.release()


def check_tls(host, address):
    # Validate again immediately before the socket call. Use the numeric address
    # directly to avoid a second DNS resolution or DNS rebinding.
    if not public_ip(address) or not public_hostname(host):
        return {"status":"blocked","message":"Non-public address refused."}
    try:
        addr = ipaddress.ip_address(address)
        family = socket.AF_INET if addr.version == 4 else socket.AF_INET6
        destination = (str(addr),443) if addr.version == 4 else (str(addr),443,0,0)
        context = ssl.create_default_context()
        with socket.socket(family, socket.SOCK_STREAM) as raw:
            raw.settimeout(1.6)
            raw.connect(destination)
            with context.wrap_socket(raw, server_hostname=host) as tls:
                cert = tls.getpeercert()
                expires = cert.get("notAfter")
                return {"status":"valid","message":"TLS certificate and hostname verified for HTTPS port 443.",
                        "protocol":tls.version(),"expires_on":dt.datetime.fromtimestamp(ssl.cert_time_to_seconds(expires),dt.timezone.utc).date().isoformat() if expires else None}
    except ssl.SSLCertVerificationError:
        return {"status":"invalid","message":"TLS certificate or hostname verification failed."}
    except (ssl.SSLError,OSError,ValueError):
        return {"status":"unavailable","message":"A verified TLS connection could not be established. Network restrictions or service configuration may be responsible."}


def lookup_rdap(host):
    parts = host.split(".")
    if len(parts) < 2 or parts[-1] not in RDAP_BASES:
        return {"status":"not_supported","message":"Registry age lookup is currently supported for .com and .net only."}
    domain = ".".join(parts[-2:])
    if not public_hostname(domain):
        return {"status":"blocked","message":"Non-public domain refused."}
    endpoint = RDAP_BASES[parts[-1]] + quote(domain, safe=".")
    try:
        # Fixed HTTPS registry host; do not follow redirects or use proxy environment.
        with httpx.Client(timeout=httpx.Timeout(2.0, connect=1.4),follow_redirects=False,trust_env=False) as client:
            with client.stream("GET",endpoint,headers={"Accept":"application/rdap+json"}) as response:
                if response.status_code != 200:
                    return {"status":"unavailable","message":"Registry record was not available."}
                raw = bytearray()
                for chunk in response.iter_bytes():
                    raw.extend(chunk)
                    if len(raw)>256*1024:
                        return {"status":"unavailable","message":"Registry response exceeded the permitted size."}
            payload = json.loads(raw)
        for event in payload.get("events",[]):
            if event.get("eventAction") == "registration":
                created = dt.datetime.fromisoformat(event["eventDate"].replace("Z","+00:00"))
                if created.tzinfo is None:
                    created = created.replace(tzinfo=dt.timezone.utc)
                age = (dt.datetime.now(dt.timezone.utc)-created).days
                if age < 0:
                    break
                return {"status":"ok","message":"Registry registration date available.","registered_on":created.date().isoformat(),"age_days":age}
        return {"status":"unavailable","message":"Registry response did not include a usable registration date."}
    except (httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError, OSError):
        return {"status":"unavailable","message":"Registry check unavailable; domain age is unknown."}


def inspect_website(value):
    from app.services.risk_engine import result, Signal
    try:
        target = parse_target(value)
    except ValueError as exc:
        return result("website",[Signal("url_format","Unsupported or malformed URL",str(exc),40)],["No network checks performed."])
    flags = [Signal(**s) for s in static_url_signals(target)]
    notes = ["Only DNS, a verified public-IP TLS connection and supported registry metadata are checked. No webpage is visited."]
    details = {"dns":{"status":"not_checked","message":"Not checked."},"tls":{"status":"not_checked","message":"Not checked."},"rdap":{"status":"not_checked","message":"Not checked."}}
    if target.userinfo or not public_hostname(target.host) or target.port != (443 if target.scheme=="https" else 80):
        notes.append("Live checks refused for local destinations, embedded credentials or non-standard ports.")
        return result("website", flags, notes, extra=details)
    if not NETWORK_SLOTS.acquire(blocking=False):
        notes.append("Website checker is busy; try again.")
        return result("website", flags, notes, extra=details)
    try:
        status, addresses = query_addresses(target.host)
        details["dns"] = {"status":status,"message":{
            "ok":"Host resolved to public address(es).", "blocked":"DNS returned a non-public destination; no connection made.",
            "nxdomain":"DNS reported no such host.", "no_answer":"No usable address record found.",
            "unavailable":"DNS lookup unavailable; no conclusion drawn."}[status]}
        if status == "blocked":
            flags.append(Signal("private_target","Non-public DNS destination","Public website checks do not connect to private or special-use addresses.",35))
        if status == "nxdomain":
            flags.append(Signal("dns","Host does not exist in DNS","Check the spelling; the supplied host did not resolve.",35))
        if status != "ok":
            return result("website",flags,notes,extra=details)
        # Parallel bounded operations; no second lookup of the submitted host.
        with ThreadPoolExecutor(max_workers=2) as pool:
            tls_job=pool.submit(check_tls,target.host,addresses[0])
            rdap_job=None if target.is_ip else pool.submit(lookup_rdap,target.host)
            details["tls"]=tls_job.result()
            details["rdap"]=rdap_job.result() if rdap_job else {"status":"not_supported","message":"Registration age not available for an IP literal."}
        if details["tls"]["status"] == "invalid":
            flags.append(Signal("tls","TLS verification failed","The HTTPS certificate could not be verified for this hostname.",38))
        if details["tls"]["status"]=="valid":
            notes.append("A valid TLS certificate encrypts a connection. It does not establish the site's legitimacy.")
        if details["rdap"]["status"]=="ok" and details["rdap"]["age_days"]<30:
            flags.append(Signal("domain_age","Very recently registered domain","A domain registered in the last 30 days deserves additional verification; age alone is not proof of fraud.",25))
        return result("website", flags, notes, coverage="Moderate" if details["tls"]["status"] in ("valid","invalid") else "Limited",extra=details)
    finally:
        NETWORK_SLOTS.release()
