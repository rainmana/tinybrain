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
                     '00ea727cbcc2b5acab4938e3894a4ec45c2bbe1b', 'helix-embedded.patch')
SLATEDB = EngineSource('slatedb', 'https://github.com/HelixDB/slatedb',
                       '747f75d851c0105a204ef1b113597e62b752f82b',
                       'aa0c1d4ebd19ccb0530c5b06c86aae00ce7990f8', 'slatedb-local-worker.patch')
ENGINES = (HELIX, SLATEDB)
