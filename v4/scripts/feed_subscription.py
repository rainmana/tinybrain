"""Optional guarded refresh shared by feed helpers. Acquisition receipts stay independent."""
from argparse import Namespace
from collections.abc import Callable
from dataclasses import dataclass
import re
from uuid import UUID


def same_snapshot(left, right):
    return left['snapshot_id'] == right['snapshot_id'] and left['sha256'] == right['sha256']


@dataclass(frozen=True)
class Subscription:
    args: Namespace
    native: Callable
    check: Callable
    feed: str
    owner: str
    current: dict
    retry: bool

    def check_prior(self, prior):
        if not self.retry:
            self.check(same_snapshot(prior, self.current),
                       f'prior {self.feed} cache differs from current subscription snapshot')

    def check_fetch(self, fetched):
        self.check(not self.args.fetch or fetched,
                   f'{self.feed} subscription poll requires a request, use a new cache or retry without --fetch')

    def guard_import(self, command, receipt):
        # If the previous commit succeeded but its confirmation was lost,
        # allow only an offline replay of the snapshot already promoted.
        if self.retry:
            self.check(same_snapshot(receipt, self.current), f'{self.feed} subscription retry differs')
        command.extend(['--expected-engagement', self.owner])

    def refresh(self, receipt):
        args = self.args
        updated = self.native(args, ['refresh-subscription', args.subscription,
                                     '--snapshot-id', receipt['snapshot_id'],
                                     '--expect-state-id', args.expect_state_id], args.data_dir)
        self.check(updated['engagement_id'] == self.owner and updated['name'] == args.subscription
                   and same_snapshot(updated['current'], receipt),
                   f'unexpected {self.feed} subscription receipt')
        return updated


def preflight(args, native, check, feed, parser, *, require_after=False):
    if args.subscription is None and args.expect_state_id is None:
        return None
    check(args.sync and args.subscription is not None and args.expect_state_id is not None,
          '--subscription and --expect-state-id require each other and --sync')
    check(not require_after or args.after is not None, f'{feed} subscription requires --after')
    check(re.fullmatch('[a-zA-Z0-9_.-]{1,128}', args.subscription)
          and re.fullmatch('[0-9a-f]{64}', args.expect_state_id),
          'invalid subscription name or state ID')
    # Only the caller can select a network destination. Compare the notebook's
    # source against that exact selection before opening a cache or connection.
    status = native(args, ['subscription-status', args.subscription], args.data_dir)
    check(status['name'] == args.subscription and status['source'] == args.endpoint
          and status['namespace'] == args.namespace and status['license'] == args.license
          and status['parser'] == parser, f'{feed} subscription source mismatch')
    current = status['current']
    owner = status['engagement_id']
    check(isinstance(owner, str) and str(UUID(owner)) == owner
          and re.fullmatch('[0-9a-f]{64}', status['state_id'])
          and re.fullmatch('[a-zA-Z0-9_.-]{1,128}', current['snapshot_id'])
          and re.fullmatch('[0-9a-f]{64}', current['sha256']),
          f'invalid {feed} subscription status')
    retry = args.expect_state_id != status['state_id']
    check(not retry or (not args.fetch and args.expect_state_id == status['previous_state_id']),
          f'{feed} subscription state mismatch')
    return Subscription(args, native, check, feed, owner, current, retry)
