"""Structured error hierarchy for Ubac operations."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class UbacError(Exception):
    """Base error carrying an explicit UBAC-Exxx code and subsystem layer."""

    code: str
    layer: str
    message: str
    recoverable: bool = True
    details: str = ""

    def __str__(self) -> str:
        base = f"[{self.code}] ({self.layer}) {self.message}"
        if self.details:
            return f"{base}: {self.details}"
        return base


class SchemaMissingError(UbacError):
    def __init__(self, schema: str, key: str | None = None) -> None:
        target = f"{schema}:{key}" if key else schema
        super().__init__(
            code="UBAC-E201",
            layer="gsettings",
            message=f"Required GSettings schema or key is unavailable: {target}",
            recoverable=False,
        )


class InvalidSettingValueError(UbacError):
    def __init__(self, schema: str, key: str, value: object, allowed: object = None) -> None:
        detail = f"allowed={allowed}" if allowed is not None else ""
        super().__init__(
            code="UBAC-E202",
            layer="gsettings",
            message=f"Value {value!r} is outside schema range for {schema} {key}",
            recoverable=True,
            details=detail,
        )


class GSettingsWriteError(UbacError):
    def __init__(self, schema: str, key: str, details: str = "") -> None:
        super().__init__(
            code="UBAC-E203",
            layer="gsettings",
            message=f"Failed writing GSettings key {schema} {key}",
            recoverable=True,
            details=details,
        )


class ReadBackMismatchError(UbacError):
    def __init__(self, schema: str, key: str, expected: object, actual: object) -> None:
        super().__init__(
            code="UBAC-E204",
            layer="gsettings",
            message=f"Read-back mismatch for {schema} {key}",
            recoverable=True,
            details=f"expected {expected!r}, read back {actual!r}",
        )


class InvalidIconThemeError(UbacError):
    def __init__(self, path: str, reason: str) -> None:
        super().__init__(
            code="UBAC-E301",
            layer="icons",
            message=f"Invalid icon theme folder '{path}'",
            recoverable=True,
            details=reason,
        )


class InvalidWallpaperError(UbacError):
    def __init__(self, path: str, reason: str) -> None:
        super().__init__(
            code="UBAC-E302",
            layer="wallpaper",
            message=f"Unsupported or unreadable wallpaper '{path}'",
            recoverable=True,
            details=reason,
        )


class InvalidFontError(UbacError):
    def __init__(self, target: str, reason: str) -> None:
        super().__init__(
            code="UBAC-E304",
            layer="fonts",
            message=f"Invalid or unsupported font '{target}'",
            recoverable=True,
            details=reason,
        )


class FontCompilationError(UbacError):
    def __init__(self, reason: str, rolled_back_to_previous: bool = True) -> None:
        suffix = " (reverted to previous Ubac font)" if rolled_back_to_previous else ""
        super().__init__(
            code="UBAC-E305",
            layer="fonts",
            message=f"Failed to compile unified Ubac font{suffix}",
            recoverable=True,
            details=reason,
        )


class PrivilegedOperationError(UbacError):
    def __init__(self, message: str, details: str = "") -> None:
        super().__init__(
            code="UBAC-E303",
            layer="polkit",
            message=message,
            recoverable=True,
            details=details,
        )


class BackupError(UbacError):
    def __init__(self, message: str, details: str = "") -> None:
        super().__init__(
            code="UBAC-E401",
            layer="backup",
            message=message,
            recoverable=False,
            details=details,
        )


class MissingDirectoryWarning(UbacError):
    def __init__(self, missing_paths: list[str]) -> None:
        self.missing_paths = missing_paths
        super().__init__(
            code="UBAC-E403",
            layer="restore",
            message="One or more recorded asset directories no longer exist on disk",
            recoverable=True,
            details=", ".join(missing_paths),
        )


class ArchiveValidationError(UbacError):
    def __init__(self, reason: str) -> None:
        super().__init__(
            code="UBAC-E405",
            layer="archive",
            message="Restore point archive failed safety or integrity validation",
            recoverable=True,
            details=reason,
        )
