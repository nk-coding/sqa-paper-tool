"""Download a handful of open-access arXiv PDFs into `samples/` (gitignored) for
pipeline development: figures, tables and math-heavy papers.

    uv run python scripts/fetch_samples.py [target_dir]
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import httpx

SAMPLES = {
    "1706.03762": "Transformer: figures, tables, equations",
    "1512.03385": "ResNet: many figures and tables",
    "1810.04805": "BERT: large tables",
    "1412.6980": "Adam: algorithm box, math heavy",
    "1312.6114": "VAE: math heavy, appendix",
    "2106.09685": "LoRA: tables, figures",
}


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "samples"
    target.mkdir(parents=True, exist_ok=True)
    headers = {"User-Agent": "sqa-paper-tool-dev/0.1 (sample fetcher)"}
    with httpx.Client(headers=headers, follow_redirects=True, timeout=60) as client:
        for arxiv_id, why in SAMPLES.items():
            out = target / f"arxiv-{arxiv_id}.pdf"
            if out.exists():
                print(f"skip {out.name} (exists)")
                continue
            resp = client.get(f"https://arxiv.org/pdf/{arxiv_id}")
            if resp.status_code != 200 or not resp.content.startswith(b"%PDF"):
                print(f"FAIL {arxiv_id}: HTTP {resp.status_code}")
                continue
            out.write_bytes(resp.content)
            print(f"ok   {out.name} ({len(resp.content) // 1024} KiB) - {why}")
            time.sleep(3)  # arXiv asks automated clients to go slowly


if __name__ == "__main__":
    main()
