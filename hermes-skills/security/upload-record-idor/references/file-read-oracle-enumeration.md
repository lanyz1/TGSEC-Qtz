# Classifying files pulled through a file-read oracle

The sweep gives you tens of thousands of URLs. Almost none are labelled, and the interesting class (ID documents) shares a shape with operator marketing material. Work cheap filters first, expensive confirmation last.

## 1. Cheap: size and dimensions

- `Content-Length < 30–40 KB` → placeholder or a 404 page. Drop without downloading.
- Some CDNs answer `HEAD` with a bogus `Content-Length` (a constant like 7 bytes) while `GET` returns the real file. If every sampled size is identical and implausible, HEAD is lying — probe with a ranged GET (`curl -r 0-200 -o /dev/null -w '%{http_code} %{size_download}'`) before you throw the batch away.
- Landscape (`w/h` ≈ 1.3–1.7) cuts the set to roughly a third. Do **not** treat it as a classifier: conference photos, posters and card composites are also 3:2.
- Portrait 3:4 (`w/h` ≈ 0.75) is mostly selfies and lifestyle photos — low priority unless hand-held-ID photos are in scope, which are tall crops.

## 1.5 One pass, two cheap signals: geometry + brightness

Shape plus brightness removes most selfies, screenshots and dark photos before any OCR:

- `1.2 <= w/h <= 1.85`, original `w >= 600`, `h >= 400`
- mean RGB ≥ ~130
- fraction of pixels with mean > 175 ≥ 0.30 (pale card stock)

On a mixed population this flags ~23% of user uploads versus ~1% of the early operator-asset range — that concentration is itself evidence the range holds user data. It stays a *candidate* filter: posters and conference photos pass it too.

Memory and throughput: decoding 40 phone photos at once while a 500k-row list is in memory gets the process SIGKILLed (exit 137). Take `w, h` from `Image.open(p).size` **before** `.convert("RGB")`/`resize`, skip any `w*h > 25_000_000`, run ~16 threads, and process the list in batches of ~2,000 with a flush per batch. Convert the URL list to JSONL first and check `wc -l` — a script that parses line-by-line against a JSON array silently processes zero rows and looks like "no hits".

## 2. Medium: fast OCR

Full-size phone photos take ~30 s per image and small print is unreliable. This gives roughly a 5× speedup and a better hit rate:

```python
im = Image.open(path).convert("RGB")
w, h = im.size
im = im.resize((900, int(h * 900 / w)), Image.LANCZOS)
im = im.crop((0, 0, 900, int(im.size[1] * 0.35)))   # title band
im.save(tmp, quality=80)
subprocess.run(["tesseract", tmp, "stdout", "-l", "chi_sim", "--psm", "6"])
```

Keyword priority — the big title survives OCR far better than small fields:

1. `中华人民共和国` (best single signal on an ID card)
2. `居民身份证`
3. `签发机关` / `有效期限` (back face)
4. `公民身份号码` (misses often at phone resolution)

10–12 threads clears a 1,000-image batch in minutes.

## 3. Expensive: vision confirmation

OCR is a filter, never proof. Load every flagged file (plus a random sample of non-flagged ones, to estimate false negatives) and read it directly. Record name, document number, visible address, dimensions and size; confirm both faces when present.

OCR mangles place names (`扶余` came back as `扶休`), so never quote an OCR-derived place name — quote what vision shows.

## 3.5 Three denominators — never mix them

Three percentages look comparable and are not:

- **candidate rate** — share of *all* files passing the geometry/brightness filter (e.g. 23% on user uploads, 1% on operator assets)
- **candidate precision** — share of *candidates* OCR flags (e.g. 2% with tesseract — a hard floor, because it misses known-good cards)
- **direct hit rate** — share of a *random, unfiltered* sample that OCR/vision confirms (e.g. 6% in that same population)

Multiplying candidate rate by precision understates the population by an order of magnitude; quoting the candidate rate as "ID-document share" overstates just as badly. Report a range bounded by the direct rate and the candidate rate, derive the headline count from the **direct** rate on a random sample, and confirm top hits with vision before any number reaches a report.

## 4. Disk-safe pipeline

1. Sweep → URL lists only (a few hundred MB of JSONL).
2. Sample and classify → estimate hit rate and total cost.
3. Stream: per batch of ~500 URLs, download → classify → keep hits → delete the rest.
4. Keep hit originals byte-for-byte; they are evidence — never re-encode the evidence copy.

A sweep of ~500k ids at ~85% liveness yields ~400k URLs; at ~1 MB average that is far past any single disk. Never start a full download pass.

## 5. Bookkeeping

- One JSONL per process during the sweep; merge after, dedupe on `cor_id`.
- Keep `cor_id` beside every URL — it is what makes the finding reproducible after the CDN URL rotates.
- Track liveness per id-range as you go: it reveals upload waves (registration campaigns) and separates operator-uploaded assets from user uploads.
