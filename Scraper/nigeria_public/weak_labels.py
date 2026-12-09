"""Build a review queue for weak business-text labels without opening the gold test."""
import argparse
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlencode


from common import Collection, sha256, write_json, write_jsonl
from sentiment import conservative_name_screen, redact_identifiers, redact_names, text_key


TERMS = "https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use"
ARTICLES = ("Moniepoint", "OPay", "Paystack", "Flutterwave", "Interswitch", "Access Bank Group",
            "Guaranty Trust Holding Company", "Zenith Bank", "United Bank for Africa", "First Bank of Nigeria",
            "Konga.com", "Jumia", "Dangote Cement", "BUA Cement", "Air Peace", "Seplat Energy")
ASPECTS = {
    "payments": r"\b(?:payments?|transactions?|transfer|cashless|wallet|remittance|merchant)\b",
    "delivery": r"\b(?:delivery|logistics|shipments?|warehouse)\b",
    "consumer_service": r"\b(?:service|customers?|support|complaints?|consumers?)\b",
    "pricing": r"\b(?:pricing|fees|commission|customer cost)\b",
}


def read(path):
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def candidate_articles(collection):
    for project, language in (("en", "eng"), ("ha", "hau"), ("ig", "ibo"), ("yo", "yor"), ("pcm", "pcm")):
        base = f"https://{project}.wikipedia.org/w/api.php"
        params = dict(action="query", prop="extracts|revisions", titles="|".join(ARTICLES),
                      redirects="1", explaintext="1", exintro="1", exchars=3000, exlimit="max",
                      rvprop="ids|timestamp", format="json", formatversion=2)
        url = f"{base}?{urlencode(params)}"
        try:
            content, collected, digest = collection.get("wikimedia_editorial_text", url, TERMS)
            data = json.loads(content)
        except (ValueError, OSError) as exc:
            collection.log(source="wikimedia_editorial_text", url=url, terms=TERMS,
                           status="unusable", language=language, reason=str(exc))
            continue
        for article in data.get("query", {}).get("pages", []):
            revisions = article.get("revisions", [])
            if not revisions or not article.get("extract"):
                continue
            revision = revisions[0]
            ref = f"https://{project}.wikipedia.org/w/index.php?oldid={revision['revid']}"
            for idx, line in enumerate(re.split(r"(?<=[.!?])\s+|\n", article["extract"])):
                text = redact_identifiers(line)
                topics = [name for name, cue in ASPECTS.items() if re.search(cue, text, re.I)]
                if not topics or not 45 <= len(text) <= 500:
                    continue
                yield dict(item_id=sha256(f"{ref}:{idx}".encode())[:24], entity=article["title"],
                           language=language, source_url=ref, requested_url=url, source_sha256=digest,
                           terms_url=TERMS, license="CC-BY-SA-4.0 text, Wikipedia contributors",
                           collected_at=collected, edited_at=revision["timestamp"], text=text,
                           aspect_candidates=topics, label_scope="whole_sentence", label_type="weak_diagnostic",
                           split="weak_review_queue", human_adjudication=None, source="wikimedia_editorial_text")


def features(text):
    terms = text_key(text).split()
    return terms + [" ".join(terms[i:i + 2]) for i in range(len(terms) - 1)]


class TextNaiveBayes:
    def __init__(self, examples):
        self.counts = defaultdict(Counter)
        for row in examples:
            self.counts[row["label"]].update(features(row["text"]))
        self.vocabulary = set().union(*(counts.keys() for counts in self.counts.values()))
        self.denominators = {label: sum(counts.values()) + len(self.vocabulary)
                             for label, counts in self.counts.items()}

    def predict(self, text):
        observed = [word for word in features(text) if word in self.vocabulary]
        scores = {
            label: sum(math.log((counts[word] + 1) / self.denominators[label]) for word in observed)
            for label, counts in self.counts.items()
        }
        label = max(scores, key=scores.get)
        score = 1 / sum(math.exp(value - scores[label]) for value in scores.values())
        return label, score, len(set(observed))


def validate(model, examples):
    pairs = Counter((row["label"], model.predict(row["text"])[0]) for row in examples)
    results = {}
    for label in sorted(model.counts):
        support = sum(count for (actual, _), count in pairs.items() if actual == label)
        guesses = sum(count for (_, predicted), count in pairs.items() if predicted == label)
        correct = pairs[label, label]
        results[label] = {"support": support, "precision": correct / guesses if guesses else 0,
                          "recall": correct / support if support else 0,
                          "f1": 2 * correct / (support + guesses) if support + guesses else 0}
    results["macro_f1"] = sum(report["f1"] for report in results.values()) / len(model.counts)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sentiment", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path)
    parser.add_argument("--lexical-mask", action="store_true")
    args = parser.parse_args()
    if bool(args.model_dir) == args.lexical_mask:
        parser.error("Choose exactly one name-screening mode")
    collection = Collection(args.out, "weak_candidate")
    rows = list(candidate_articles(collection))
    if rows and args.lexical_mask:
        conservative_name_screen(rows, collection)
    elif rows:
        redact_names(rows, args.model_dir)
    by_split = {split: defaultdict(list) for split in ("train", "validation")}
    for split, groups in by_split.items():
        for row in read(args.sentiment / f"{split}.jsonl"):
            groups[row["language"]].append(row)
    audits = {}
    scored = []
    for language, train in by_split["train"].items():
        valid = by_split["validation"][language]
        selected = [row for row in rows if row["language"] == language and len(text_key(row["text"])) >= 12]
        if not valid or not selected or len({row["label"] for row in train}) < 2:
            continue
        model = TextNaiveBayes(train)
        report = validate(model, valid)
        audits[language] = {"validation_rows": len(valid), "validation_classification": report,
                            "candidate_documents": len(selected), "domain": "NollySenti product/movie reviews"}
        for row in selected:
            label, confidence, n_tokens = model.predict(row["text"])
            row["weak_label"] = label if confidence >= 0.85 and n_tokens >= 3 and report["macro_f1"] >= 0.60 else None
            row["weak_score"] = round(confidence, 6)
            scored.append(row)
    unique = {text_key(row["text"]): row for row in scored}
    exported = sorted(unique.values(), key=lambda r: (r["language"], r["item_id"]))
    write_jsonl(args.out / "review_queue.jsonl", exported)
    write_json(args.out / "weak_validation.json", dict(
        candidates=len(rows), retained=len(exported), counts=dict(Counter(r["weak_label"] or "abstained" for r in exported)),
        transfer_validation="unverified on target domain", in_source_validation=audits,
        threshold=0.85, model="word and bigram multinomial naive Bayes", gold_test_opened=False))
    print(f"Weak review queue contains {len(exported)} candidate sentences")


if __name__ == "__main__":
    main()
