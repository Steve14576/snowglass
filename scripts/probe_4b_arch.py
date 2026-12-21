# /// script
# requires-python = ">=3.12"
# dependencies = ["gguf==0.19.0"]
# ///
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import model_import
arch = model_import.read_arch(Path(__file__).resolve().parent.parent / 'data/gguf/Qwen3.5-4B-Q4_K_M.gguf')
print('arch =', arch)
