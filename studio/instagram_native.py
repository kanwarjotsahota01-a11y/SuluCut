"""Script-aware second acoustic model for maximum-accuracy Punjabi/Hindi/Urdu.

This reuses the existing SuluCut Omnilingual ONNX decoding helpers without changing
the YouTube/live model, recognizer pool or configuration.
"""
import hashlib
import unicodedata
from pathlib import Path

NATIVE_REPO="csukuangfj/sherpa-onnx-omnilingual-asr-1600-languages-1B-ctc-int8-2025-11-12"
REVISION="17db76eab583b0b868ffb0df104ab879145087e5"
MODEL_SHA="f7b74c964039162423b83e3fa950ce24810c9a635d9ff8468b5f4d142b7c1e8c"
TOKENS_SHA="f6541787d8060867baa6804f4910ba055cd57bb5"
SCRIPTS={"pa":"Guru","hi":"Deva","ur":"Arab"}


def script_fraction(words,lang):
    bounds={"pa":(0x0a00,0x0a7f),"hi":(0x0900,0x097f),"ur":(0x0600,0x077f)}
    if lang not in bounds:
        return 1
    a,b=bounds[lang]
    letters=[c for w in words for c in w["w"] if unicodedata.category(c)[0] in ("L","M")]
    return sum(a<=ord(c)<=b for c in letters)/max(1,len(letters))


def gurmukhi_candidate(words):
    """Convert only matching Devanagari letters to Gurmukhi, never translate speech.

    The scripts share an Indic layout but are not identical. Every converted word
    needs correction and is marked uncertain, not represented as verified text.
    """
    out=[]
    for word in words:
        changed=False
        text=[]
        for ch in word["w"]:
            if 0x0900<=ord(ch)<=0x097f:
                target=chr(ord(ch)+0x100)
                if unicodedata.name(target,"").startswith("GURMUKHI"):
                    text.append(target);changed=True;continue
            text.append(ch)
        out.append(dict(word,w=unicodedata.normalize("NFC","".join(text)),uncertain=True if changed else word["uncertain"]))
    return out


def verify_files(path,stop):
    from .instagram_engine import cancelled
    for filename,expected,size,strong in (("model.int8.onnx",MODEL_SHA,1031628252,True),("tokens.txt",TOKENS_SHA,86423,False)):
        f=path/filename
        if f.stat().st_size!=size:
            raise ValueError("Native speech model size mismatch.")
        digest=hashlib.sha256() if strong else hashlib.sha1(f"blob {size}\0".encode())
        with f.open("rb") as source:
            for block in iter(lambda:source.read(1024*1024),b""):
                cancelled(stop)
                digest.update(block)
        if digest.hexdigest()!=expected:
            raise ValueError("Native speech model checksum mismatch.")
    return path


def model_path(cache,offline,stop):
    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import LocalEntryNotFoundError
    # A previously installed original SuluCut model may be reused only if it matches the pinned checksums.
    existing=cache.parent/"sherpa-onnx-omnilingual-asr-1600-languages-1B-ctc-int8-2025-11-12"
    if (existing/"model.int8.onnx").exists():
        try:
            return verify_files(existing,stop)
        except (ValueError,OSError):
            pass
    opts=dict(repo_id=NATIVE_REPO,revision=REVISION,allow_patterns=["model.int8.onnx","tokens.txt"],cache_dir=str(cache/"native"),token=False)
    try:
        path=Path(snapshot_download(local_files_only=True,**opts))
    except LocalEntryNotFoundError:
        if offline:
            raise
        path=Path(snapshot_download(local_files_only=False,**opts))
    return verify_files(path,stop)


def recognize(samples,lang,duration,cache,offline,progress,stop):
    import numpy as np
    from . import fetch_model,transcribe
    from .instagram_engine import cancelled,clean_words
    progress("Checking the native-script verification model",None)
    d=model_path(cache,offline,stop)
    rec=transcribe._World(d)
    result=[]
    for a,b in transcribe._chunks((samples*32768).clip(-32768,32767).astype(np.int16)):
        cancelled(stop)
        seg=samples[a:b]
        if len(seg)<4800 or np.sqrt(np.mean(seg*seg))<.003:
            continue
        y=rec.answer(seg)
        every=rec._allowed(fetch_model.alphabets(lang))
        free=every[y[:,every].argmax(axis=1)]
        spoken=y[np.arange(len(y)),free]>y[:,0]
        own=rec._allowed((SCRIPTS[lang],))
        best=np.where(spoken,own[y[:,own].argmax(axis=1)],0)
        new=np.flatnonzero((best>3)&(np.diff(best,prepend=-1)!=0))
        tokens=[rec.letters[best[i]] for i in new]
        times=[round(float(i)*rec.STEP,2) for i in new]
        result.extend(dict(w,p=.5,uncertain=True) for w in transcribe._words(tokens,times,a,b) if w["e"]>w["s"])
        progress("Rechecking original-language spelling",round(85+10*b/len(samples)))
    del rec
    return clean_words(result,duration)
