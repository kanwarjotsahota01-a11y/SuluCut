"""Independent Instagram engine regression. Optional real ASR: SULUCUT_IG_TEST_MODEL_CACHE=<base model cache>."""
import base64
import hashlib
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from studio import instagram_engine as e
from studio import windows_update as up
from studio import instagram_native as native


def main():
    with tempfile.TemporaryDirectory(prefix="sc-ig-test-") as directory:
        d=Path(directory)
        assert len(e.presets())==30 and len({s["name"] for s in e.presets()})==30
        words=e.clean_words([dict(w="hello",s=0,e=.4,p=.9),dict(w="hello",s=.03,e=.41,p=.8),dict(w="hello",s=.5,e=.9,p=.4)],1)
        assert len(words)==2 and words[1]["uncertain"]
        converted=native.gurmukhi_candidate([dict(w="मेरे",s=0,e=1,p=.9,uncertain=False)])
        assert converted[0]["w"]=="ਮੇਰੇ" and converted[0]["uncertain"]
        assert native.script_fraction(converted,"pa")==1
        assert e.verify([dict(w="test",s=0,e=.5,p=.3)],[dict(w="text",s=.03,e=.5,p=.9)],1)[0]["uncertain"]
        assert "00:00:00,000" in e.transcript(words,"srt") and e.transcript(words,"vtt").startswith("WEBVTT")
        assert e.transcript(words,"txt").strip()=="hello hello"
        try:
            e.clean_words([dict(w="bad\ufffd",s=0,e=.5)],1)
            raise AssertionError("Corrupt word passed")
        except ValueError:
            pass
        assert e.dimensions(dict(width=1920,height=1080),"9:16",1080)==(1080,1920)
        assert e.dimensions(dict(width=1920,height=1080),"16:9",2160)==(3840,2160)
        src=d/"source.mov"
        e.run(["ffmpeg","-y","-v","error","-f","lavfi","-i","color=s=180x320:r=30:c=0x222222",
               "-f","lavfi","-i","sine=frequency=440:sample_rate=48000","-t","1.2","-c:v","libx264",
               "-pix_fmt","yuv420p","-c:a","aac",str(src)])
        meta=e.probe(src)
        e.extract_audio(src,d/"sound.wav",lambda:False)
        assert e.waveform(d/"sound.wav")
        original_hash=hashlib.sha256(src.read_bytes()).hexdigest()
        # Known captions, not ASR: test real rendering of all four scripts and all thirty presets.
        multilingual=e.clean_words([dict(w="ਸਤਿ",s=.05,e=.3,p=.9),dict(w="श्री",s=.3,e=.55,p=.9),
                                     dict(w="سلام",s=.55,e=.8,p=.9),dict(w="Hello",s=.8,e=1.1,p=.9)],meta["duration"])
        hashes=set()
        for st in e.presets():
            target=d/f"render-{st['id']}.mp4"
            info=e.render_video(src,target,meta,multilingual,st,"9:16",360,"30",lambda:False)
            assert (info["width"],info["height"])==(360,640)
            frame=e.run(["ffmpeg","-v","error","-ss","0.6","-i",str(target),"-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","pipe:1"])
            hashes.add(hashlib.sha256(frame).hexdigest())
            assert len(frame)==360*640*3
            # Non-background pixel change shows the actual subtitle filter drew content.
            assert max(frame)>80,f"Preset {st['name']} did not draw captions"
        print(f"Rendered 30 presets: {len(hashes)} distinct frame hashes; multilingual caption pixels present.",flush=True)
        assert len(hashes)>=26
        assert hashlib.sha256(src.read_bytes()).hexdigest()==original_hash
        try:
            e.run(["ffmpeg","-version"],lambda:True)
        except InterruptedError:
            pass
        try:
            e.cancelled(lambda:True)
            raise AssertionError("Cancellation did not stop")
        except InterruptedError:
            pass
        # Metadata signing, integrity and HTTPS allowlist (not actual Windows Authenticode).
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
        key=Ed25519PrivateKey.generate()
        pub=key.public_key().public_bytes(Encoding.PEM,PublicFormat.SubjectPublicKeyInfo)
        manifest=dict(version="2026.12.21",repo=up.REPO,installer="SuluCut-Setup-2026.12.21.exe",sha256="a"*64,size=123,signer_thumbprint="A"*40)
        raw=json.dumps(manifest).encode();sig=base64.b64encode(key.sign(raw))
        assert up.verified_manifest(raw,sig,pub)==manifest
        for invalid in (raw+b" ",raw.replace(b"123",b"124")):
            try:
                up.verified_manifest(invalid,sig,pub)
                raise AssertionError("Tampered update metadata accepted")
            except Exception as exc:
                assert not isinstance(exc,AssertionError)
        fake=d/"unsigned.exe";fake.write_bytes(b"not an installer")
        try:
            up.verify_installer(fake,manifest)
            raise AssertionError("Bad installer accepted")
        except ValueError:
            pass
        assert not up.trusted_url("http://github.com") and not up.trusted_url("https://github.com.evil.example")
        print("Caption cleanup, timestamps, export, source preservation, metadata signature and tamper rejection passed.",flush=True)
        cache=os.environ.get("SULUCUT_IG_TEST_MODEL_CACHE")
        if cache:
            src=d/"speech.mp4"
            script="Hello everyone. This is a test of automatic captions. I am recording a video for Instagram."
            e.run(["ffmpeg","-y","-v","error","-f","lavfi","-i","color=s=360x640:r=30:c=0x222222","-f","lavfi","-i",f"flite=text='{script}':voice=slt","-shortest","-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",str(src)])
            meta=e.probe(src);e.extract_audio(src,d/"english.wav",lambda:False)
            os.environ["SULUCUT_INSTAGRAM_OFFLINE"]="1"
            t=time.monotonic()
            heard,lang,device,model=e.transcribe(d/"english.wav","fast","auto",meta["duration"],Path(cache),lambda *_:None,lambda:False)
            norm=lambda text: re.findall(r"\w+",text.casefold())
            expected,actual=norm(script),norm(e.transcript(heard,"txt"))
            print(f"Actual offline ASR: {lang}/{device}/{model}, {time.monotonic()-t:.2f}s, expected {expected}, heard {actual}",flush=True)
            assert lang=="en" and expected==actual
            output=d/"instagram.mp4"
            exported=e.render_video(src,output,meta,heard,e.presets()[0],"9:16",1080,"30",lambda:False)
            assert exported["width"]==1080 and exported["height"]==1920
        else:
            print("SKIP actual ASR: set SULUCUT_IG_TEST_MODEL_CACHE to a local verified base model cache.")


if __name__=="__main__":
    main()
