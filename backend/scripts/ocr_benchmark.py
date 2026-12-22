"""Measure how well the document reader copes with realistic uploads (fictional documents only).

    cd backend && python -m scripts.ocr_benchmark                 # everything
    python -m scripts.ocr_benchmark --people heldout --captures photo,photo_shadow
    python -m scripts.ocr_benchmark --save-images /tmp/samples    # also write the images

"wrong" is the number to watch: a value the reader reported as reliable that is not what the page
says. A missing or low-confidence value only sends the document to a person; a wrong one can mislead.
"""
from __future__ import annotations

import os

os.environ.setdefault("OMP_THREAD_LIMIT", "1")  # one thread per Tesseract; documents run in parallel instead

import argparse
import json
import re
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from scripts.realistic_samples import CAPTURES, PEOPLE, SAMPLES, capture


def _squash(v: str | None) -> str:
    return re.sub(r"[\s.,:]+", " ", v or "").strip().upper()


def run_case(case: tuple[str, str, str, int, str | None]) -> dict:
    import cv2

    from ai_engine.pipeline import process_document

    cv2.setNumThreads(1)
    who, sample_name, how, seed, save = case
    person, sample = PEOPLE[who], SAMPLES[sample_name]
    data = capture(sample.render(person), how, seed)
    if save:
        (Path(save) / f"{who}-{sample_name}-{how}-{seed}.jpg").write_bytes(data)
    t = time.perf_counter()
    r = process_document(data, "image/jpeg")
    out = {"who": who, "sample": sample_name, "capture": how, "seed": seed, "seconds": round(time.perf_counter() - t, 1),
           "type": r.classification.doc_type, "type_ok": r.classification.doc_type == sample.doc_type, "ocr_confidence": r.ocr.mean_confidence, "fields": {}, "text": r.ocr.full_text}
    for name, want in sample.expected(person).items():
        f = r.fields.get(name)
        got = (f.normalized_value or f.value) if f else None
        right = any(_squash(g) == _squash(want) for g in ((f.normalized_value, f.value) if f else ()))
        state = "missing" if got is None else "ok" if right and f.status == "extracted" else "ok_low" if right else "wrong" if f.status == "extracted" else "wrong_low"
        out["fields"][name] = {"state": state, "got": got, "want": want}
    return out


def _table(results: list[dict], key: str) -> None:
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in results:
        groups[r[key]].append(r)
    groups["TOTAL"] = results
    print(f"\n{key:22}{'type right':>12}{'fields right':>14}{'wrong':>8}{'seconds':>9}")
    for g, rs in groups.items():
        fs = [f["state"] for r in rs for f in r["fields"].values()]
        good = sum(s in ("ok", "ok_low") for s in fs)
        print(f"{g:22}{sum(r['type_ok'] for r in rs):>7}/{len(rs):<4}{good:>8}/{len(fs):<5}{fs.count('wrong'):>8}{sum(r['seconds'] for r in rs) / len(rs):>9.1f}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--people", default=",".join(PEOPLE))
    ap.add_argument("--samples", default=",".join(SAMPLES))
    ap.add_argument("--captures", default=",".join(CAPTURES))
    ap.add_argument("--seeds", default="1")
    ap.add_argument("--save-images")
    ap.add_argument("--json", help="write every result, including the text read, to this file")
    ap.add_argument("--show-errors", action="store_true")
    a = ap.parse_args()
    if a.save_images:
        Path(a.save_images).mkdir(parents=True, exist_ok=True)
    cases = [(w, s, c, int(n), a.save_images) for w in a.people.split(",") for s in a.samples.split(",") for c in a.captures.split(",") for n in a.seeds.split(",")]
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        results = list(pool.map(run_case, cases))
    _table(results, "sample")
    _table(results, "capture")
    if a.show_errors:
        for r in results:
            for name, f in r["fields"].items():
                if f["state"] not in ("ok", "ok_low"):
                    print(f"{r['who']}/{r['sample']}/{r['capture']}: {name} {f['state']}: got {f['got']!r}, want {f['want']!r}")
    if a.json:
        Path(a.json).write_text(json.dumps(results, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
