"""Signed full-installer updates for installed Windows copies. Never run a branch ZIP."""
import base64
import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import httpx

from . import config

REPO = "kanwarjotsahota01-a11y/SuluCut"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
MAX_INSTALLER = 512*1024*1024


def enabled():
    import sys
    return sys.platform == "win32"


def key_path():
    value = config.env("SULUCUT_UPDATE_PUBLIC_KEY_FILE")
    return Path(value) if value else None


def version(value):
    if not re.fullmatch(r"\d{1,4}\.\d{1,4}\.\d{1,4}", str(value)):
        raise ValueError("Invalid release version.")
    return tuple(map(int,value.split(".")))


def current_version():
    return str(config.build_info(config.ROOT).get("version") or config.RELEASE.replace("-","."))


def verified_manifest(raw, sig, public_key):
    from cryptography.hazmat.primitives.serialization import load_pem_public_key
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    if len(raw)>64*1024 or len(sig)>1024:
        raise ValueError("Update metadata is too large.")
    key=load_pem_public_key(public_key)
    if not isinstance(key,Ed25519PublicKey):
        raise ValueError("Update public key must be Ed25519.")
    key.verify(base64.b64decode(sig.strip(),validate=True),raw)
    manifest=json.loads(raw)
    v=manifest["version"]
    version(v)
    if manifest.get("repo")!=REPO or manifest.get("installer")!=f"SuluCut-Setup-{v}.exe":
        raise ValueError("Incorrect release identity.")
    if not re.fullmatch(r"[0-9a-f]{64}",manifest.get("sha256","")) or not re.fullmatch(r"[0-9A-F]{40}",manifest.get("signer_thumbprint","")):
        raise ValueError("Update integrity or signer metadata is missing.")
    if not isinstance(manifest.get("size"),int) or not 0<manifest["size"]<=MAX_INSTALLER:
        raise ValueError("Invalid installer size.")
    return manifest


def trusted_url(url):
    u=urlparse(url)
    return u.scheme=="https" and not u.username and not u.password and u.hostname in (
        "github.com","api.github.com","release-assets.githubusercontent.com","objects.githubusercontent.com")


def download(url, limit, out=None, progress=lambda *_:None):
    # No credentials are attached and no insecure or arbitrary redirect is followed.
    with httpx.Client(timeout=60,follow_redirects=False) as client:
        for _ in range(5):
            if not trusted_url(url):
                raise ValueError("Untrusted update download address.")
            with client.stream("GET",url,headers={"User-Agent":"SuluCut-signed-update"}) as r:
                if r.is_redirect:
                    url=str(r.url.join(r.headers["location"]))
                    continue
                r.raise_for_status()
                declared=int(r.headers.get("content-length") or 0)
                if declared>limit:
                    raise ValueError("Update download is too large.")
                total=0
                data=bytearray()
                for chunk in r.iter_bytes():
                    total+=len(chunk)
                    if total>limit:
                        raise ValueError("Update download exceeds its size.")
                    if out:
                        out.write(chunk)
                    else:
                        data.extend(chunk)
                    progress(total,declared)
                return bytes(data)
        raise ValueError("Too many update redirects.")


def latest():
    key=key_path()
    if not key or not key.is_file():
        raise RuntimeError("Signed Windows updates need the trusted publisher's public key. No unsigned update will be run.")
    release=json.loads(download(API,2*1024*1024))
    if release.get("draft") or release.get("prerelease"):
        return None
    assets={a["name"]:a["browser_download_url"] for a in release["assets"]}
    if not {"sulucut-update.json","sulucut-update.sig"}<=assets.keys():
        raise RuntimeError("The latest release does not provide signed update metadata.")
    m=verified_manifest(download(assets["sulucut-update.json"],64*1024),
                        download(assets["sulucut-update.sig"],1024),key.read_bytes())
    if release.get("tag_name")!="v"+m["version"] or m["installer"] not in assets:
        raise ValueError("Release and signed metadata do not match.")
    if version(m["version"])<=version(current_version()):
        return None
    return {"current":current_version(),"latest":m["version"],"behind":None,"notes":[{"title":str(m.get("notes",""))[:1500],"date":""}],
            "url":f"https://github.com/{REPO}/releases/tag/v{m['version']}","restart":False,"manifest":m,"installer_url":assets[m["installer"]]}


def verify_installer(path, manifest):
    if path.stat().st_size!=manifest["size"]:
        raise ValueError("Installer size does not match signed metadata.")
    digest=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):
            digest.update(block)
        if digest.hexdigest()!=manifest["sha256"]:
            raise ValueError("Installer checksum does not match signed metadata.")
    # Authenticode must be valid and belong to the publisher identified by the signed manifest.
    # Pass the file via an environment variable, not by injecting it into a PowerShell command.
    script=("$s=Get-AuthenticodeSignature -LiteralPath $env:SULUCUT_VERIFIED_INSTALLER;"
            "if($s.Status -ne 'Valid' -or $null -eq $s.SignerCertificate){exit 1};"
            "$s.SignerCertificate.Thumbprint")
    result=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",script],
                          capture_output=True,text=True,timeout=60,
                          env={**os.environ,"SULUCUT_VERIFIED_INSTALLER":str(path)})
    if result.returncode or result.stdout.strip().upper()!=manifest["signer_thumbprint"]:
        raise ValueError("Windows could not verify the installer's publisher signature.")


def fetch_installer(found, progress):
    m=found["manifest"]
    d=config.DATA_DIR/"updates"
    d.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix="SuluCut-",suffix=".exe",dir=d,delete=False) as out:
        path=Path(out.name)
        try:
            download(found["installer_url"],m["size"],out,progress)
        except Exception:
            out.close()
            path.unlink(missing_ok=True)
            raise
    try:
        verify_installer(path,m)
        return path
    except Exception:
        path.unlink(missing_ok=True)
        raise
