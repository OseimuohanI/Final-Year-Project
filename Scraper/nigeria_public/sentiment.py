"""Sanitise author-released sentiment corpora and preserve their official splits."""
import argparse
import csv
import html
import io
import json
import re
import time
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import Collection, sha256, write_json, write_jsonl


NOLLY_REV = "8960e8b24aa5b65eeec145b5858142892e1c0154"
NOLLY_BASE = f"https://huggingface.co/datasets/Davlan/nollysenti/resolve/{NOLLY_REV}"
NOLLY_TERMS = "https://huggingface.co/datasets/Davlan/nollysenti"
SPLITS = {"train": "train", "dev": "validation", "test": "test"}
NOLLY_LANGS = {"en": "eng", "ha": "hau", "ig": "ibo", "pcm": "pcm", "yo": "yor"}
LABELS = {"negative", "neutral", "positive"}
IDENTIFIERS = re.compile(
    r"https?://\S+|www\.\S+|\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b|"
    r"(?<![\w@])[@#][\w.\u0300-\u036f]+|\b(?:userlink|url|@user)\b|"
    r"(?<!\w)\+?\d(?:[.()\s-]*\d){6,}(?!\w)",
    re.IGNORECASE,
)
CAPITAL_NAMES = re.compile(r"(?<!\w)[^\W\d_]+(?:[’'-][^\W\d_]+)*(?: +[^\W\d_]+(?:[’'-][^\W\d_]+)*)+", re.UNICODE)
EN_CUES = re.compile(r"\b(?:the|this|with|because|would|want|people|business|customer|banking|service|network|payment)\b", re.I)
LOCAL_CUES = {
    "hau": re.compile(r"\b(?:kuma|wannan|amma|haka|su|idan|yake|yana|wannan|kudi|kuɗi)\b", re.I),
    "ibo": re.compile(r"\b(?:biko|anyị|unu|nke|bụ|maka|ego|ụlọ|anyị)\b", re.I),
    "yor": re.compile(r"\b(?:àwọn|ṣùgbọ́n|ṣugbọn|nígbà|ní|wọn|ẹ̀yin|owó|owọn|oja|ọjà)\b", re.I),
    "pcm": re.compile(r"\b(?:wey|dey|una|abeg|wetin|sabi|na|wuna)\b", re.I),
}
NAME_REV = "ba5843cd08aa491d5f96a5e809e71eb9ec461391"
NAME_TERMS = "https://huggingface.co/datasets/masakhane/masakhaner2"
WORD = re.compile(r"[^\W\d_]+(?:[’'-][^\W\d_]+)*", re.UNICODE)


def redact_identifiers(text):
    normal = unicodedata.normalize("NFC", html.unescape(text))
    normal = IDENTIFIERS.sub(" [REDACTED] ", normal)
    return " ".join(normal.split()).strip()


def remove_names(text, spans):
    matches = [(obj["start"], obj["end"]) for obj in spans if obj["entity_group"] == "PER"]
    for match in CAPITAL_NAMES.finditer(text):
        tokens = match.group().split()
        if len(tokens) >= 2 and all(token[0].isupper() for token in tokens):
            matches.append(match.span())
    intervals = []
    for start, end in sorted(set(matches)):
        if intervals and start <= intervals[-1][1]:
            intervals[-1][1] = max(intervals[-1][1], end)
        else:
            intervals.append([start, end])
    for start, end in reversed(intervals):
        text = text[:start] + " [REDACTED] " + text[end:]
    return " ".join(text.split()).strip()



def text_key(text):
    # Preserve diacritics. Ignore punctuation and mask placement for duplicate grouping.
    folded = text.casefold().replace("[redacted]", " ")
    return " ".join(re.findall(r"[^\W_]+", folded, flags=re.UNICODE))


def collect(collection):
    def partition(item):
        code, language, split, assigned = item
        path = f"{code}/{split}.tsv"
        resolves = [f"{NOLLY_BASE}/{path}", f"{NOLLY_BASE.replace('/resolve/', '/raw/')}/{path}",
                    f"{NOLLY_BASE}/{path}?download=true"]
        for attempt, url in enumerate(resolves):
            try:
                content, collected_at, digest = collection.get("nollysenti", url, NOLLY_TERMS)
                reader = csv.reader(io.StringIO(content.decode("utf-8-sig")), delimiter="\t", quoting=csv.QUOTE_NONE)
                header = next(reader)
                if len(header) == 2 and header[-1].strip().lower() == "sentiment":
                    break
                collection.log(source="nollysenti", url=url, status="unexpected_tsv_header", terms=NOLLY_TERMS)
            except (OSError, ValueError, StopIteration) as exc:
                collection.log(source="nollysenti", url=url, status="retry", terms=NOLLY_TERMS, reason=str(exc))
            time.sleep(2 ** attempt)
        else:
            raise ValueError(f"All pinned NollySenti routes failed for {path}")
        rows, excluded = [], Counter()
        for number, raw in enumerate(reader, 2):
            if len(raw) != 2 or raw[-1].strip().lower() not in LABELS:
                excluded["invalid_row"] += 1
                continue
            text = redact_identifiers(raw[0])
            if len(text_key(text)) < 8 or len(text) > 1200 or re.match(r"^RT\b", text):
                excluded["short_long_or_repost"] += 1
                continue
            rows.append(dict(
                item_id=sha256(f"nollysenti:{NOLLY_REV}:{code}:{split}:{number}".encode())[:24],
                source="nollysenti", source_url=url, source_row=number, source_sha256=digest,
                source_revision=NOLLY_REV, collected_at=collected_at, licence="CC-BY-SA-4.0",
                terms_url=NOLLY_TERMS, language=language, label=raw[-1].strip().lower(),
                split=assigned, text=text, domain="nollywood_review",
                label_scope="whole_text", label_type="publisher_human_judgment",
                evidence_span=None, entity_id=None, published_at=None, translation=language != "eng",
                code_mixed_candidate=bool(language in LOCAL_CUES and EN_CUES.search(text)
                                          and LOCAL_CUES[language].search(text)),
            ))
        return rows, excluded

    items = [(code, lang, split, assigned) for code, lang in NOLLY_LANGS.items()
             for split, assigned in SPLITS.items()]
    rows, sizes = [], Counter()
    with ThreadPoolExecutor(max_workers=3) as pool:
        for partition_rows, excluded in pool.map(partition, items):
            sizes["source_files"] += 1
            sizes.update(excluded)
            rows.extend(partition_rows)
    return rows, sizes


def build_name_lexicon(collection):
    people, others = Counter(), Counter()
    base = f"https://raw.githubusercontent.com/masakhane-io/masakhane-ner/{NAME_REV}/MasakhaNER2.0/data"

    def load_language(lang):
        for url in (f"{base}/{lang}/train.txt", f"{base}/{lang}/train.txt?raw=1"):
            try:
                return collection.get("masakhaner2_name_screen_only", url, NAME_TERMS)[0]
            except OSError:
                time.sleep(2)
        raise ValueError(f"Unable to fetch the pinned privacy lexicon source: {lang}")

    with ThreadPoolExecutor(max_workers=3) as pool:
        for content in pool.map(load_language, ("hau", "ibo", "pcm", "yor")):
            for fields in (line.split() for line in content.decode("utf-8-sig").splitlines()):
                if len(fields) < 2:
                    continue
                token = unicodedata.normalize("NFC", fields[0]).casefold()
                if not WORD.fullmatch(token) or len(token) < 3:
                    continue
                if fields[-1].endswith("-PER"):
                    people[token] += 1
                else:
                    others[token] += 1
    if len(people) < 100:
        raise ValueError("No usable author-annotated person span lexicon")
    return {name for name, count in people.items() if count >= others[name]}


def conservative_name_screen(rows, collection):
    lexicon = build_name_lexicon(collection)
    safe_initial = {"a", "an", "i", "it", "he", "she", "they", "we", "the", "this", "that",
                    "me", "my", "our", "what", "when", "where", "why", "how", "you", "your",
                    "not", "no", "yes", "here", "there", "if", "good", "great", "bad", "very"}
    for row in rows:
        text = row["text"]
        ranges = []
        for token in WORD.finditer(text):
            value = token.group()
            if value == "REDACTED" and token.start() and text[token.start()-1] == "[":
                continue
            if value.casefold() in lexicon or (value[0].isupper() and value.casefold() not in safe_initial):
                ranges.append({"start": token.start(), "end": token.end(), "entity_group": "PER"})
        row["text"] = remove_names(text, ranges)
    return {"method": "conservative uppercase masking plus in-memory MasakhaNER2 person-span tokens",
            "source": NAME_TERMS, "source_revision": NAME_REV, "terms": "AFL-3.0"}


def choose_splits(items):
    # Keep the original holdout. Quarantine training/validation copies of holdout text.
    group = defaultdict(list)
    for row in items:
        key = text_key(row["text"])
        if len(key) >= 8:
            group[key].append(row)
    priority = {"train": 0, "validation": 1, "test": 2}
    clean = []
    for key, rows in group.items():
        if len({r["label"] for r in rows}) > 1:
            continue
        preferred = max(rows, key=lambda r: (priority[r["split"]], r["item_id"]))
        preferred["duplicate_cluster_id"] = sha256(key.encode())[:24]
        clean.append(preferred)
    return sorted(clean, key=lambda r: (r["source"], r["language"], r["source_row"]))


def redact_names(rows, model_dir):
    import torch
    from transformers import AutoModelForTokenClassification, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True, trust_remote_code=False)
    model = AutoModelForTokenClassification.from_pretrained(model_dir, local_files_only=True, use_safetensors=True)
    model.eval()
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    model.to(device)
    person_labels = {int(k) for k, label in model.config.id2label.items() if label.upper().endswith("PER")}
    if not person_labels:
        raise ValueError("The redaction model must include person labels")
    texts = [row["text"] for row in rows]
    for first in range(0, len(rows), 24):
        batch = texts[first:first + 24]
        encoded = tokenizer(batch, padding=True, truncation=True, max_length=512,
                            return_tensors="pt", return_offsets_mapping=True)
        offsets = encoded.pop("offset_mapping").tolist()
        with torch.inference_mode():
            probs = model(**encoded.to(device)).logits.float().softmax(-1).cpu()
        for j, (text, ranges) in enumerate(zip(batch, offsets)):
            if max((end for _, end in ranges), default=0) < len(text.rstrip()):
                rows[first + j]["text"] = ""
                continue
            spans = [
                {"start": start, "end": end, "entity_group": "PER"}
                for idx, (start, end) in enumerate(ranges)
                if end > start and sum(float(probs[j, idx, label]) for label in person_labels) >= 0.22
            ]
            # Join overlapping token spans before redacting. Subword continuations
            # widen to the token boundaries to avoid leaving a partial name.
            expanded = []
            for span in spans:
                start, end = span["start"], span["end"]
                while start > 0 and text[start - 1].isalpha():
                    start -= 1
                while end < len(text) and text[end].isalpha():
                    end += 1
                if expanded and start <= expanded[-1]["end"]:
                    expanded[-1]["end"] = max(end, expanded[-1]["end"])
                else:
                    expanded.append({"start": start, "end": end, "entity_group": "PER"})
            rows[first + j]["text"] = remove_names(text, expanded)
        if first % 1200 == 0:
            print(f"Person-name screening {first}/{len(rows)}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--model-dir", type=Path)
    parser.add_argument("--lexical-mask", action="store_true")
    args = parser.parse_args()
    if bool(args.model_dir) == args.lexical_mask:
        parser.error("Choose exactly one of --model-dir and --lexical-mask")
    collection = Collection(args.out, "sentiment")
    rows, upstream = collect(collection)
    if args.lexical_mask:
        masking = conservative_name_screen(rows, collection)
    else:
        model_manifest = args.model_dir / "source.json"
        if not model_manifest.is_file():
            parser.error("--model-dir must include source.json with the model revision and verified weights")
        redact_names(rows, args.model_dir)
        masking = json.loads(model_manifest.read_text())
    clean = choose_splits(rows)
    for split in SPLITS.values():
        write_jsonl(args.out / f"{split}.jsonl", (row for row in clean if row["split"] == split))
    counts = Counter((r["source"], r["language"], r["split"], r["label"]) for r in clean)
    write_json(args.out / "counts.json", {
        "raw_candidate_count": len(rows), "retained": len(clean), "upstream_files_and_exclusions": dict(upstream),
        "counts": [{"source": k[0], "language": k[1], "split": k[2], "label": k[3], "count": val}
                   for k, val in sorted(counts.items())],
        "code_mixed_candidates": dict(Counter(r["language"] for r in clean if r["code_mixed_candidate"])),
        "name_screening": masking,
    })
    print(f"Retained {len(clean)} rows")


if __name__ == "__main__":
    main()
