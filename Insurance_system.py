
import datetime as dt
import json
from pathlib import Path

DATA_FILE = Path("policies_system.json")
VALID_TYPES = ("health", "vehicle", "life")
VALID_STATUSES = ("submitted", "approved", "rejected")


class Claim:
    """Represents a single insurance claim filed against a policy."""

    def __init__(self, claim_id: int, amount: float, reason: str, status: str = "submitted") -> None:
        if amount <= 0:
            raise ValueError("Claim amount must be greater than zero.")
        if not reason.strip():
            raise ValueError("Claim reason cannot be empty.")
        self.claim_id = claim_id
        self.amount = round(amount, 2)
        self.reason = reason.strip()
        self.set_status(status)

    def set_status(self, new_status: str) -> None:
        normalized = new_status.strip().lower()
        if normalized not in VALID_STATUSES:
            raise ValueError(f"Status must be one of: {', '.join(VALID_STATUSES)}.")
        self.status = normalized

    def to_dict(self) -> dict:
        return {
            "claim_id": self.claim_id,
            "amount": self.amount,
            "reason": self.reason,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Claim":
        return cls(
            claim_id=data["claim_id"],
            amount=data["amount"],
            reason=data.get("reason", "General claim"),
            status=data.get("status", "submitted"),
        )


class Policy:
    """Represents an insurance policy and manages its claims and renewal status."""

    def __init__(
        self,
        policy_id: int,
        holder: str,
        policy_type: str,
        premium: float,
        coverage: float,
        renewal_date: str,
        claims: list[Claim] | None = None,
    ) -> None:
        clean_holder = holder.strip()
        clean_type = policy_type.strip().lower()
        if not clean_holder:
            raise ValueError("Policy holder name cannot be empty.")
        if clean_type not in VALID_TYPES:
            raise ValueError(f"Policy type must be one of: {', '.join(VALID_TYPES)}.")
        if premium <= 0 or coverage <= 0:
            raise ValueError("Premium and coverage must be greater than zero.")

        self.policy_id = policy_id
        self.holder = clean_holder
        self.policy_type = clean_type
        self.premium = round(premium, 2)
        self.coverage = round(coverage, 2)
        self.renewal_date = dt.date.fromisoformat(renewal_date)
        self.claims: list[Claim] = claims if claims is not None else []

    def days_until_renewal(self, ref_date: dt.date | None = None) -> int:
        today = ref_date or dt.date.today()
        return (self.renewal_date - today).days

    def renewal_status(self, alert_days: int = 30) -> str:
        days = self.days_until_renewal()
        if days < 0:
            return f"OVERDUE by {abs(days)} day(s)"
        if days <= alert_days:
            return f"RENEW SOON ({days} day(s) left)"
        return f"ACTIVE ({days} day(s) left)"

    def approved_claim_total(self) -> float:
        total = sum(c.amount for c in self.claims if c.status == "approved")
        return round(total, 2)

    def remaining_coverage(self) -> float:
        return round(max(0.0, self.coverage - self.approved_claim_total()), 2)

    def file_claim(self, amount: float, reason: str) -> Claim:
        if amount > self.remaining_coverage():
            raise ValueError(
                f"Claim amount ({amount:.2f}) exceeds remaining coverage ({self.remaining_coverage():.2f})."
            )
        next_claim_id = max((c.claim_id for c in self.claims), default=0) + 1
        claim = Claim(next_claim_id, amount, reason)
        self.claims.append(claim)
        return claim

    def get_claim(self, claim_id: int) -> Claim | None:
        return next((c for c in self.claims if c.claim_id == claim_id), None)

    def to_dict(self) -> dict:
        return {
            "policy_id": self.policy_id,
            "holder": self.holder,
            "policy_type": self.policy_type,
            "premium": self.premium,
            "coverage": self.coverage,
            "renewal_date": self.renewal_date.isoformat(),
            "claims": [c.to_dict() for c in self.claims],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Policy":
        claims = [Claim.from_dict(item) for item in data.get("claims", [])]
        return cls(
            policy_id=data["policy_id"],
            holder=data["holder"],
            policy_type=data["policy_type"],
            premium=data["premium"],
            coverage=data["coverage"],
            renewal_date=data["renewal_date"],
            claims=claims,
        )


class PolicyManager:
    """Manages a collection of policies and handles JSON persistence."""

    def __init__(self, storage_path: Path = DATA_FILE) -> None:
        self.storage_path = storage_path
        self.policies: list[Policy] = self._load()

    def _load(self) -> list[Policy]:
        if not self.storage_path.exists():
            return []
        raw_text = self.storage_path.read_text(encoding="utf-8").strip()
        if not raw_text:
            return []
        raw_items = json.loads(raw_text)
        return [Policy.from_dict(item) for item in raw_items]

    def save(self) -> None:
        payload = [p.to_dict() for p in self.policies]
        self.storage_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def create_policy(
        self, holder: str, policy_type: str, premium: float, coverage: float, renewal_date: str
    ) -> Policy:
        next_id = max((p.policy_id for p in self.policies), default=100) + 1
        policy = Policy(next_id, holder, policy_type, premium, coverage, renewal_date)
        self.policies.append(policy)
        self.save()
        return policy

    def find_policy(self, policy_id: int) -> Policy | None:
        return next((p for p in self.policies if p.policy_id == policy_id), None)

    def search_by_holder(self, query: str) -> list[Policy]:
        needle = query.strip().lower()
        return [p for p in self.policies if needle in p.holder.lower()]

    def filter_by_type(self, policy_type: str) -> list[Policy]:
        target = policy_type.strip().lower()
        return [p for p in self.policies if p.policy_type == target]

    def upcoming_renewals(self, within_days: int = 30) -> list[Policy]:
        return [p for p in self.policies if p.days_until_renewal() <= within_days]


def prompt_float(label: str) -> float:
    raw = input(f"{label}: ").strip()
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError(f"'{raw}' is not a valid number.") from exc


def prompt_int(label: str) -> int:
    raw = input(f"{label}: ").strip()
    if not raw.isdigit():
        raise ValueError(f"'{raw}' must be a positive whole number.")
    return int(raw)


def print_policy_summary(policy: Policy) -> None:
    print(
        f"\nPolicy #{policy.policy_id} | Holder: {policy.holder} | Type: {policy.policy_type.upper()}\n"
        f"  Premium: {policy.premium:.2f} | Coverage: {policy.coverage:.2f} | "
        f"Remaining Coverage: {policy.remaining_coverage():.2f}\n"
        f"  Renewal Date: {policy.renewal_date.isoformat()} | Status: {policy.renewal_status()}\n"
        f"  Claims ({len(policy.claims)}):"
    )
    if not policy.claims:
        print("    No claims filed.")
    for claim in policy.claims:
        print(
            f"    - Claim #{claim.claim_id}: {claim.amount:.2f} | "
            f"Status: {claim.status.upper()} | Reason: {claim.reason}"
        )


def handle_add_policy(manager: PolicyManager) -> None:
    holder = input("Holder name: ")
    policy_type = input("Policy type (health / vehicle / life): ")
    premium = prompt_float("Annual premium")
    coverage = prompt_float("Total coverage")
    renewal_date = input("Renewal date (YYYY-MM-DD): ").strip()
    policy = manager.create_policy(holder, policy_type, premium, coverage, renewal_date)
    print(f"Created Policy #{policy.policy_id} for {policy.holder}.")


def handle_file_claim(manager: PolicyManager) -> None:
    pid = prompt_int("Policy ID")
    policy = manager.find_policy(pid)
    if not policy:
        print(f"Policy #{pid} not found.")
        return
    amount = prompt_float("Claim amount")
    reason = input("Reason for claim: ")
    claim = policy.file_claim(amount, reason)
    manager.save()
    print(f"Claim #{claim.claim_id} filed under Policy #{policy.policy_id} ({claim.status}).")


def handle_update_claim(manager: PolicyManager) -> None:
    pid = prompt_int("Policy ID")
    policy = manager.find_policy(pid)
    if not policy:
        print(f"Policy #{pid} not found.")
        return
    cid = prompt_int("Claim ID")
    claim = policy.get_claim(cid)
    if not claim:
        print(f"Claim #{cid} not found under Policy #{pid}.")
        return
    new_status = input("New status (submitted / approved / rejected): ")
    claim.set_status(new_status)
    manager.save()
    print(f"Updated Claim #{claim.claim_id} to {claim.status.upper()}.")


def handle_search_or_filter(manager: PolicyManager) -> None:
    print("a. Search by holder name")
    print("b. Filter by policy type")
    sub = input("Choose (a/b): ").strip().lower()
    if sub == "a":
        matches = manager.search_by_holder(input("Holder name keyword: "))
    elif sub == "b":
        ptype = input("Policy type (health / vehicle / life): ").strip().lower()
        if ptype not in VALID_TYPES:
            print("Invalid policy type.")
            return
        matches = manager.filter_by_type(ptype)
    else:
        print("Invalid option.")
        return

    if not matches:
        print("No matching policies found.")
        return
    for pol in matches:
        print_policy_summary(pol)


def handle_renewals(manager: PolicyManager) -> None:
    days = prompt_int("Show policies due within how many days (including overdue)")
    due_policies = manager.upcoming_renewals(days)
    if not due_policies:
        print(f"No policies due within {days} day(s).")
        return
    for pol in due_policies:
        print(f"#{pol.policy_id} | {pol.holder} | {pol.renewal_status()}")


def main() -> None:
    manager = PolicyManager()
    menu = (
        "\n=== Insurance Policy & Claim Manager ===\n"
        "1. Add Policy\n"
        "2. View All Policies\n"
        "3. File a Claim\n"
        "4. Update Claim Status\n"
        "5. Search / Filter Policies\n"
        "6. Check Renewals & Overdue Policies\n"
        "7. Exit"
    )
    while True:
        print(menu)
        choice = input("Choose (1-7): ").strip()
        try:
            if choice == "1":
                handle_add_policy(manager)
            elif choice == "2":
                if not manager.policies:
                    print("No policies stored yet.")
                for pol in manager.policies:
                    print_policy_summary(pol)
            elif choice == "3":
                handle_file_claim(manager)
            elif choice == "4":
                handle_update_claim(manager)
            elif choice == "5":
                handle_search_or_filter(manager)
            elif choice == "6":
                handle_renewals(manager)
            elif choice == "7":
                manager.save()
                print("Data saved. Goodbye.")
                break
            else:
                print("Invalid choice. Pick 1 to 7.")
        except ValueError as err:
            print(f"Input/Rule Error: {err}")


if __name__ == "__main__":
    main()