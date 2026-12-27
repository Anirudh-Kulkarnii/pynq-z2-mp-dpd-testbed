import pathlib, yaml
ROOT = pathlib.Path(__file__).resolve().parents[1]
def load_yaml(path):
    p = pathlib.Path(path)
    if not p.is_absolute(): p = ROOT / p
    with open(p) as f: return yaml.safe_load(f)
def load_system(path="config/system.yaml"): return load_yaml(path)
