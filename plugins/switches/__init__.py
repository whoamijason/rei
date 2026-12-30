"""
REI - Switch Profile Registry (plugins/switches/__init__.py)

Centralizes per-vendor profiles for passive/active auto-detection and manual
selection from the SWITCHES -> SERIAL CONSOLE menu.
"""

from typing import Dict, List, Optional, Sequence

from .base import (
    CommandExecStatus,
    CommandExecutionRecord,
    Finding,
    FindingsCollector,
    ISwitchProfile,
    SWITCH_AUDIT_SCHEMA_VERSION,
    SWITCH_MENU_CATEGORIES,
    SerialConnectionProtocol,
    SwitchAuditOutcome,
    SwitchCategory,
    SwitchCommand,
    build_empty_switch_audit,
    get_switch_category_label,
    normalize_switch_category,
    sanitize_credentials_from_text,
    truncate_command_output,
)
from .cisco_ios import CiscoIOSProfile, get_mock_cisco_2960s_outputs
from .generic_serial import GenericSerialProfile
from .hpe_aruba_cx import HPEArubaCXProfile
from .hpe_aruba_switch import HPEArubaSwitchProfile
from .hpe_comware import HPEComwareProfile
from .tplink_jetstream import TPLinkJetStreamProfile


class SwitchProfileRegistry:
    """Extensible registry of switch profiles by vendor."""

    def __init__(self, profiles: Optional[Sequence[ISwitchProfile]] = None):
        self._profiles: Dict[str, ISwitchProfile] = {}
        default_list = profiles if profiles is not None else (
            CiscoIOSProfile(),
            TPLinkJetStreamProfile(),
            HPEArubaCXProfile(),
            HPEArubaSwitchProfile(),
            HPEComwareProfile(),
            GenericSerialProfile(),
        )
        for prof in default_list:
            self.register(prof)

    def register(self, profile: ISwitchProfile) -> None:
        """Registers or replaces a vendor profile by its vendor_id."""
        self._profiles[profile.vendor_id] = profile

    def get(self, vendor_id: Optional[str]) -> Optional[ISwitchProfile]:
        """Retrieves a registered profile by its vendor_id."""
        if not vendor_id:
            return None
        return self._profiles.get(vendor_id.strip().lower())

    def get_fallback(self) -> ISwitchProfile:
        """Returns the generic fallback profile."""
        return self._profiles.get("generic") or GenericSerialProfile()

    def list_profiles(self) -> List[ISwitchProfile]:
        """Returns all registered profiles in priority order."""
        return list(self._profiles.values())

    def detect_passive(self, banner: str, prompt: str = "", min_score: float = 0.25) -> Optional[ISwitchProfile]:
        """Selects the highest-confidence profile passively from banner and prompt."""
        best_profile: Optional[ISwitchProfile] = None
        best_score = min_score
        for prof in self._profiles.values():
            if prof.vendor_id == "generic":
                continue
            score = prof.match_passive(banner, prompt)
            if score > best_score:
                best_score = score
                best_profile = prof
        return best_profile

    def detect_from_probe(self, output: str, min_score: float = 0.30) -> ISwitchProfile:
        """Selects the best profile after evaluating safe probe output."""
        best_profile: Optional[ISwitchProfile] = None
        best_score = min_score
        for prof in self._profiles.values():
            if prof.vendor_id == "generic":
                continue
            score = prof.match_probe_output(output)
            if score > best_score:
                best_score = score
                best_profile = prof
        return best_profile or self.get_fallback()


DEFAULT_SWITCH_REGISTRY = SwitchProfileRegistry()

__all__ = [
    "CommandExecStatus",
    "CommandExecutionRecord",
    "Finding",
    "FindingsCollector",
    "ISwitchProfile",
    "SWITCH_AUDIT_SCHEMA_VERSION",
    "SWITCH_MENU_CATEGORIES",
    "SerialConnectionProtocol",
    "SwitchAuditOutcome",
    "SwitchCategory",
    "SwitchCommand",
    "SwitchProfileRegistry",
    "DEFAULT_SWITCH_REGISTRY",
    "CiscoIOSProfile",
    "TPLinkJetStreamProfile",
    "HPEArubaCXProfile",
    "HPEArubaSwitchProfile",
    "HPEComwareProfile",
    "GenericSerialProfile",
    "build_empty_switch_audit",
    "get_mock_cisco_2960s_outputs",
    "get_switch_category_label",
    "normalize_switch_category",
    "sanitize_credentials_from_text",
    "truncate_command_output",
]
