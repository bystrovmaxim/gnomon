"""The organization-local follow forest. Each outgoing edge belongs to one tab."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Link:
    target: str
    binding: str


class Following:
    def __init__(self) -> None:
        self.links: dict[str, Link] = {}
        self.incoming: dict[str, set[str]] = {}
        self.revision = 0

    def root(self, account: str) -> str:
        while account in self.links:
            account = self.links[account].target
        return account

    def descendants(self, account: str) -> set[str]:
        result: set[str] = set()
        pending = [account]
        while pending:
            for child in self.incoming.get(pending.pop(), ()):
                result.add(child)
                pending.append(child)
        return result

    def unlink(self, account: str) -> Link | None:
        link = self.links.pop(account, None)
        if link:
            children = self.incoming[link.target]
            children.remove(account)
            if not children:
                del self.incoming[link.target]
            self.revision += 1
        return link

    def follow(self, account: str, target: str, binding: str) -> bool:
        if self.root(target) == account or target == account or target in self.descendants(account):
            return False
        self.unlink(account)
        self.links[account] = Link(target, binding)
        self.incoming.setdefault(target, set()).add(account)
        self.revision += 1
        return True
