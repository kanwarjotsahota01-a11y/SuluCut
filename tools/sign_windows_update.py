"""Create signed metadata for an already Authenticode-signed installer; never publishes anything."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

p=argparse.ArgumentParser(description=__doc__)
p.add_argument("installer",type=Path)
p.add_argument("--version",required=True)
p.add_argument("--key",type=Path,required=True,help="Offline Ed25519 private PEM, outside the repository")
p.add_argument("--signer-thumbprint",required=True)
p.add_argument("--notes",default="")
p.add_argument("--output",type=Path,required=True)
args=p.parse_args()
import re
if not re.fullmatch(r"\d{1,4}\.\d{1,4}\.\d{1,4}",args.version) or args.installer.name!=f"SuluCut-Setup-{args.version}.exe":
    p.error("Installer filename and version must match.")
thumb=args.signer_thumbprint.replace(" ","").upper()
if not re.fullmatch(r"[0-9A-F]{40}",thumb):
    p.error("Enter the actual Authenticode signer certificate thumbprint.")
key=load_pem_private_key(args.key.read_bytes(),password=None)
if not isinstance(key,Ed25519PrivateKey):
    p.error("Key must be Ed25519.")
digest=hashlib.sha256()
with args.installer.open("rb") as f:
    for block in iter(lambda:f.read(1024*1024),b""):
        digest.update(block)
raw=json.dumps(dict(repo="kanwarjotsahota01-a11y/SuluCut",version=args.version,installer=args.installer.name,
                    size=args.installer.stat().st_size,sha256=digest.hexdigest(),signer_thumbprint=thumb,notes=args.notes),ensure_ascii=False).encode()
args.output.mkdir(parents=True,exist_ok=True)
(args.output/"sulucut-update.json").write_bytes(raw)
(args.output/"sulucut-update.sig").write_bytes(base64.b64encode(key.sign(raw)))
print("Signed metadata created locally. Verify the installer signature before publishing.")
