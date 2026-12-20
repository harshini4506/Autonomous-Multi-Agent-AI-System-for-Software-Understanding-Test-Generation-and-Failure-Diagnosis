import os
import re
import shutil
import zipfile
from pathlib import Path
from typing import Tuple, List, Optional
from backend.app.config import settings

SECRET_PATTERNS = [
    re.compile(r'(?i)(api[_-]?key|secret[_-]?key|access[_-]?token|auth[_-]?token|password|passwd|private[_-]?key)\s*[:=]\s*["\']?([a-zA-Z0-9_\-\.]{8,})["\']?'),
    re.compile(r'(?i)(sk-[a-zA-Z0-9]{20,})'),  # OpenAI style
    re.compile(r'(?i)(ghp_[a-zA-Z0-9]{20,})'),  # GitHub PAT
    re.compile(r'(?i)(AKIA[0-9A-Z]{16})'),       # AWS Access Key
]

ALLOWLISTED_COMMAND_PREFIXES = [
    "pytest",
    "python -m pytest",
    "coverage run",
    "python -m coverage",
    "python",
    "pip list",
]

DISALLOWED_COMMAND_PATTERNS = [
    re.compile(r'(?i)(rm\s+-rf|del\s+/f|format\s+|mkfs|shutdown|curl\s+.*\|\s*(bash|sh)|wget\s+.*\|\s*(bash|sh))'),
    re.compile(r'(?i)(powershell\s+-enc|cmd\.exe\s+/c)'),
]

class SecuritySandbox:
    @staticmethod
    def extract_zip_safely(zip_path: Path, target_dir: Path) -> List[str]:
        """
        Safely extract zip archive preventing Zip Slip / Directory Traversal attacks.
        Returns list of extracted file paths.
        """
        target_dir = target_dir.resolve()
        target_dir.mkdir(parents=True, exist_ok=True)
        extracted_files = []

        with zipfile.ZipFile(zip_path, 'r') as zf:
            for member in zf.infolist():
                # Block path traversal attempts
                member_path = Path(member.filename)
                if member_path.is_absolute() or ".." in member_path.parts:
                    raise ValueError(f"Malicious zip entry detected (path traversal attempt): {member.filename}")

                resolved_target = (target_dir / member_path).resolve()
                if not resolved_target.is_relative_to(target_dir):
                    raise ValueError(f"Malicious zip entry detected escaping target directory: {member.filename}")

                # Check uncompressed size
                if member.file_size > settings.MAX_FILE_SIZE_BYTES:
                    raise ValueError(f"File {member.filename} exceeds maximum size threshold ({member.file_size} bytes)")

                zf.extract(member, target_dir)
                if not member.is_dir():
                    extracted_files.append(str(resolved_target))

        return extracted_files

    @staticmethod
    def create_isolated_workspace(repo_disk_path: Path, workspace_id: str) -> Path:
        """
        Create a disposable workspace copy for workspace isolation.

        This copy is not an OS security sandbox: it does not restrict network access,
        resource use, or child-process creation.
        """
        repo_disk_path = repo_disk_path.resolve()
        workspace_dir = (settings.WORKSPACES_DIR / workspace_id).resolve()
        if workspace_dir.exists():
            shutil.rmtree(workspace_dir, ignore_errors=True)
        
        # Copy repository tree excluding .git, __pycache__, .venv
        def ignore_patterns(path, names):
            ignored = set()
            for name in names:
                if name in [".git", "__pycache__", ".pytest_cache", ".coverage", "venv", ".venv"]:
                    ignored.add(name)
            return ignored

        shutil.copytree(repo_disk_path, workspace_dir, ignore=ignore_patterns)
        return workspace_dir

    @staticmethod
    def validate_command(command: str) -> Tuple[bool, str]:
        """
        Validates if the command conforms to safety policy.
        """
        command_clean = command.strip()
        for pattern in DISALLOWED_COMMAND_PATTERNS:
            if pattern.search(command_clean):
                return False, f"Prohibited destructive command pattern detected: {command_clean}"

        is_allowed = any(command_clean.startswith(prefix) for prefix in ALLOWLISTED_COMMAND_PREFIXES)
        if not is_allowed:
            return False, f"Command '{command_clean}' is not in the allowlist ({', '.join(ALLOWLISTED_COMMAND_PREFIXES)})"

        return True, "Command approved"

    @staticmethod
    def redact_secrets(text: str) -> str:
        """
        Redacts sensitive tokens, API keys, or passwords from logs and prompts.
        """
        if not text:
            return text
        sanitized = text
        for pattern in SECRET_PATTERNS:
            sanitized = pattern.sub(r'\1=***REDACTED***', sanitized)
        return sanitized

    @staticmethod
    def is_safe_subpath(base_dir: Path, target_path: Path) -> bool:
        """
        Ensures target_path is within base_dir.
        """
        try:
            base_resolved = base_dir.resolve()
            target_resolved = target_path.resolve()
            return target_resolved.is_relative_to(base_resolved)
        except Exception:
            return False
