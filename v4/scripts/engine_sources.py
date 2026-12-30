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
                     'ccecc186b35bd748c0573451b0ccfe3aca9330eb', 'helix-embedded.patch')
SLATEDB = EngineSource('slatedb', 'https://github.com/HelixDB/slatedb',
                       '747f75d851c0105a204ef1b113597e62b752f82b',
                       'a902cbee1c1713c10f87c3f621e5c2fe19f63ac0', 'slatedb-local-worker.patch')
ENGINES = (HELIX, SLATEDB)
