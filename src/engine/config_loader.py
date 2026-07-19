import yaml
from pathlib import Path
from src.engine.domain_adapter import DomainConfig

def load_domain_config(filepath: str | Path) -> DomainConfig:
    with open(filepath, 'r') as f:
        data = yaml.safe_load(f)
    return DomainConfig(**data)
