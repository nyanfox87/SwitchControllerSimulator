from pathlib import Path

import pytest
import yaml

from src.keymap import load_keymap

CONFIGS = sorted((Path(__file__).parents[1] / "configs").glob("*.yaml"))


class _NoDuplicates(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        keys = [k.value for k, _ in node.value]
        assert len(keys) == len(set(keys)), f"duplicate key in {keys}"
        return super().construct_mapping(node, deep)


@pytest.mark.parametrize("path", CONFIGS, ids=lambda p: p.stem)
def test_keymap_loads_without_duplicates(path):
    yaml.load(path.read_text(), Loader=_NoDuplicates)
    assert load_keymap(path).all_keys()
