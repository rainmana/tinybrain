"""Source revisions and patched Git trees used by the native builds."""
from typing import NamedTuple


class EngineSource(NamedTuple):
    name: str
    repository: str
    commit: str
    tree: str
    patch: str

    @property
    def source_url(self):
        return f'{self.repository}/tree/{self.commit}'


HELIX = EngineSource('helix', 'https://github.com/HelixDB/helix-db',
                     '5be60bdaa13ea8890ae35b65a0780ec8cce80dc8',
                     'e77028d8db33de2bb97f4ed3204f2f1ae11d40d7', 'helix-embedded.patch')
SLATEDB = EngineSource('slatedb', 'https://github.com/HelixDB/slatedb',
                       '747f75d851c0105a204ef1b113597e62b752f82b',
                       'b2225393d01aad9ddd6eb515f2d4c609fb128acb', 'slatedb-local-worker.patch')
ENGINES = (HELIX, SLATEDB)
