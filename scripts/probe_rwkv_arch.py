# /// script
# requires-python = ">=3.12"
# dependencies = ["gguf==0.19.0"]
# ///
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import model_import
arch = model_import.read_arch(Path(__file__).resolve().parent.parent / 'data/gguf/rwkv7-0.1B-g1-iq3_xxs.gguf')
print('arch =', arch)
