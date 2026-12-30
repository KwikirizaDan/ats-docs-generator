"""Phase 2 accuracy check: run the Profile agent on a local CV and print what it read.

    python -m app.agents.check_profile path/to/cv.pdf [--json]

No database, and nothing is stored. The CV goes to the AI provider, as it would in production.
"""

import argparse
import asyncio
import re
import sys
from pathlib import Path

from app.agents.profile import make_profile_extractor
from app.core.config import get_settings
from app.schemas.profile import ProfileRecord
from app.services.cv_text import CvTextError, extract_cv_text
from app.services.grounding import Evidence, unsupported_claims
from app.services.profile_text import profile_summary


async def main(filename: str, data: bytes, as_json: bool) -> None:
    settings = get_settings()
    extractor = make_profile_extractor(settings)
    if extractor is None:
        sys.exit("Set DEEPSEEK_API_KEY in backend/.env first.")
    try:
        text = extract_cv_text(filename, data)
    except CvTextError as exc:
        sys.exit(f"Could not read CV: {exc}")
    profile, usage = await extractor.extract(text, None, [])
    record = ProfileRecord(profile=profile, warnings=unsupported_claims(profile, Evidence(text)))
    if as_json:
        print(record.model_dump_json(indent=2))
    else:
        print(re.sub(r"</?[bi]>", "", profile_summary(record)))
    print(f"\n[{usage.model}: {usage.input_tokens} in / {usage.output_tokens} out tokens]")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("cv", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(args.cv.name, args.cv.read_bytes(), args.json))
