"""Compare Sarvam's image-capable models on a folder of test photos.

Run from the backend folder:
  uv run python scripts/compare_photo_models.py --photos <folder> [--models gemma4,glm5.3-flash]

Name each photo after what it shows: pothole.jpg, garbage.jpg, drain.jpg, streetlight.jpg,
leak.jpg, and control.jpg for a photo that is NOT a civic issue (for example a pet).
This spends a small amount of Sarvam credit. Use fictional or openly licensed photos only.
"""

import argparse
import sys
import time
from pathlib import Path

from app.core.config import get_settings
from app.processing.images import prepare_photo
from app.processing.sarvam_client import SarvamClient, SarvamError

CATEGORIES = ["pothole", "garbage", "drainage", "streetlight", "water leakage"]
EXPECTED = {
    "pothole": "pothole",
    "garbage": "garbage",
    "drain": "drainage",
    "streetlight": "streetlight",
    "leak": "water leakage",
    "control": "not_a_civic_issue",
}
DEFAULT_MODELS = ["gemma4", "glm5.3-flash", "deepseekv4.1-flash-1017", "qwen38-27b"]


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--photos", required=True, type=Path)
    parser.add_argument("--models", default=",".join(DEFAULT_MODELS))
    args = parser.parse_args()

    client = SarvamClient(get_settings())
    photos = sorted(p for p in args.photos.glob("*.jpg") if p.stem in EXPECTED)
    if not photos:
        print("No photos with the expected names were found.", file=sys.stderr)
        return 1
    prepared = {p.stem: prepare_photo(p.read_bytes()) for p in photos}

    columns = f"{'model':28} {'photo':12} {'answer':20} {'ok':3} {'secs':>5} {'in/out tokens':>14}"
    print(f"{columns}  summary")
    totals: dict[str, list[float]] = {}
    for model in args.models.split(","):
        for stem, image in prepared.items():
            started = time.perf_counter()
            try:
                result = client.describe_photo(image.jpeg, categories=CATEGORIES, model=model)
            except SarvamError as error:
                print(
                    f"{model:28} {stem:12} {'ERROR':20} {'-':3} {'':>5} {'':>14}  {str(error)[:70]}"
                )
                totals.setdefault(model, []).append(float("nan"))
                continue
            seconds = time.perf_counter() - started
            answer = result.findings.issue_category
            correct = answer == EXPECTED[stem]
            usage = result.usage
            print(
                f"{model:28} {stem:12} {answer:20} {'yes' if correct else 'NO':3} {seconds:5.1f} "
                f"{str(usage.prompt_tokens) + '/' + str(usage.completion_tokens):>14}  "
                f"{result.findings.summary[:70].encode('ascii', 'replace').decode()}"
            )
            totals.setdefault(model, []).append(1.0 if correct else 0.0)
    print("\nCorrect category per model:")
    for model, scores in totals.items():
        valid = [s for s in scores if s == s]
        print(
            f"  {model:28} {int(sum(valid))}/{len(scores)}"
            + ("  (some calls failed)" if len(valid) < len(scores) else "")
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
