"""Run the original holdout protocol with the verified vectorized solver."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT))

import feature_ablation
from review_frozen import fit

if __name__ == '__main__':
    feature_ablation.fit = fit
    feature_ablation.main()
