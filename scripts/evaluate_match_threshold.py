"""
Measures how well MATCH_THRESHOLD separates the same person from different people.

Uses the same steps as the app: RetinaFace detection, 30% crop margin, InsightFace embedding, cosine similarity.

Photos:
    people/<name>/*.jpg   one folder per person, only that person in each photo, at least 2 photos each
    strangers/*.jpg       optional extra photos of people who are not in people/

Run (stop the worker first if Docker is short of memory):
    docker compose run --rm --no-deps app python -m scripts.evaluate_match_threshold --people people --strangers test_images

Photos never leave this computer; only scores are printed.
"""
import argparse
import itertools
from pathlib import Path

import cv2
import numpy as np
from retinaface import RetinaFace

from src.services.v1.embedding_service import _face_app
from src.services.v1.face_service import crop_face
from src.utils import MATCH_THRESHOLD, MIN_CONFIDENCE
from src.utils.similarity import cosine_similarity

IMAGES = {".jpg", ".jpeg", ".png"}


def embeddings(path: Path, largest_only: bool) -> list[np.ndarray]:
    img = cv2.imread(str(path))
    found = RetinaFace.detect_faces(img) if img is not None else None
    if not isinstance(found, dict):
        return []
    areas = [f["facial_area"] for f in found.values() if f["score"] >= MIN_CONFIDENCE]
    areas.sort(key=lambda a: (a[2] - a[0]) * (a[3] - a[1]), reverse=True)
    result = []
    for area in areas[:1] if largest_only else areas:
        faces = _face_app.get(crop_face(img, area))
        if faces:
            result.append(faces[0].embedding)
    return result


def photos(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir() if p.suffix.lower() in IMAGES)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--people", type=Path, required=True)
    parser.add_argument("--strangers", type=Path)
    args = parser.parse_args()

    people = {}
    for folder in sorted(p for p in args.people.iterdir() if p.is_dir()):
        files = photos(folder)
        people[folder.name] = [e for f in files for e in embeddings(f, largest_only=True)]
        print(f"{folder.name}: face found in {len(people[folder.name])} of {len(files)} photos", flush=True)
    strangers = [e for f in photos(args.strangers) for e in embeddings(f, largest_only=False)] if args.strangers else []

    same = [cosine_similarity(a, b) for faces in people.values() for a, b in itertools.combinations(faces, 2)]
    different = [cosine_similarity(a, b) for x, y in itertools.combinations(people.values(), 2) for a in x for b in y]
    different += [cosine_similarity(a, b) for faces in people.values() for a in faces for b in strangers]
    if not same or not different:
        raise SystemExit("Need at least one person with 2 usable photos, and a second person or --strangers.")

    print(f"\nSame person:      {len(same)} pairs, lowest {min(same):.3f}, middle {np.median(same):.3f}, highest {max(same):.3f}")
    print(f"Different people: {len(different)} pairs, middle {np.median(different):.3f}, highest {max(different):.3f}")
    print("\nthreshold | right matches kept | wrong matches let in")
    for t in sorted({*np.round(np.arange(0.30, 0.76, 0.05), 2).tolist(), float(MATCH_THRESHOLD)}):
        kept, wrong = sum(s >= t for s in same), sum(d >= t for d in different)
        mark = "  <- current" if t == MATCH_THRESHOLD else ""
        print(f"   {t:.2f}   | {kept:4d} of {len(same)} ({kept / len(same):4.0%}) | {wrong:4d} of {len(different)} ({wrong / len(different):.2%}){mark}")

    if len(people) < 10:
        print(f"\nOnly {len(people)} person/people with photos: treat this as a first look. Use 20 or more before changing the threshold.")


if __name__ == "__main__":
    main()
