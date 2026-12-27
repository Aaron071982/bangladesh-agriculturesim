"""Import manifest: the provenance contract a data steward fills in before boundaries are loaded."""

import zipfile
from datetime import date, datetime
from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

from app.domain import (
    AccessClassification,
    AdminLevel,
    AliasType,
    CodeSystem,
    LicenseStatus,
    UsePermission,
)

SLUG = r"^[a-z0-9][a-z0-9\-_.]*$"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SourceSpec(_Strict):
    slug: str = Field(pattern=SLUG, max_length=100)
    name: str
    publisher: str
    homepage_url: HttpUrl | None = None
    description: str | None = None


class DatasetSpec(_Strict):
    slug: str = Field(pattern=SLUG, max_length=150)
    title: str
    description: str | None = None
    version: str | None = None
    source_url: HttpUrl | None = None
    accessed_at: datetime | None = None
    license_name: str | None = None
    license_url: HttpUrl | None = None
    license_status: LicenseStatus = LicenseStatus.UNVERIFIED
    license_verified_by: str | None = None
    license_verified_at: datetime | None = None
    citation: str | None = None
    geographic_coverage: str | None = None
    temporal_coverage_start: date | None = None
    temporal_coverage_end: date | None = None
    quality_notes: str | None = None

    @model_validator(mode="after")
    def _verified_needs_evidence(self) -> Self:
        if self.license_status is LicenseStatus.VERIFIED and not (
            self.license_name and self.license_verified_by and self.license_verified_at
        ):
            raise ValueError(
                "license_status 'verified' requires license_name, license_verified_by "
                "and license_verified_at"
            )
        return self


class GovernanceSpec(_Strict):
    """Licence and use metadata recorded on the dataset (Phase 2 governance fields)."""

    source_organization: str | None = None
    publication_date: date | None = None
    license_evidence: Path | None = Field(
        default=None, description="Archived licence snapshot, relative to the manifest"
    )
    attribution: str | None = None
    commercial_use: UsePermission = UsePermission.UNKNOWN
    redistribution: UsePermission = UsePermission.UNKNOWN
    access_classification: AccessClassification = AccessClassification.OPEN
    crs: str | None = None
    intended_uses: str | None = None
    prohibited_uses: str | None = None


class BoundaryVersionSpec(_Strict):
    code: str = Field(pattern=SLUG, max_length=100)
    name: str
    description: str | None = None
    valid_from: date | None = None
    valid_to: date | None = None
    set_default: bool = False


class LayerSpec(_Strict):
    level: AdminLevel
    path: Path = Field(
        description="GeoJSON file relative to the manifest, or a member name inside `archive`"
    )
    code_field: str
    name_en_field: str
    name_bn_field: str | None = None
    parent_code_field: str | None = None
    area_field: str | None = Field(default=None, description="Source-reported area in km²")
    valid_on_field: str | None = None
    expected_count: int | None = Field(
        default=None, ge=1, description="Count stated by the source; the import fails otherwise"
    )

    @model_validator(mode="after")
    def _parent_field(self) -> Self:
        if self.level is AdminLevel.DIVISION and self.parent_code_field:
            raise ValueError("division layers must not declare parent_code_field")
        if self.level is not AdminLevel.DIVISION and not self.parent_code_field:
            raise ValueError(f"{self.level.value} layer requires parent_code_field")
        return self


class AliasLayerSpec(_Strict):
    """Names for existing units taken from another layer of the same release (e.g. older
    spellings in a gazetteer layer). Only names that differ from the unit's name are kept."""

    path: Path
    code_fields: dict[AdminLevel, str] = Field(description="Code property per level")
    level_field: str = Field(description="Property holding the numeric admin level (1-3)")
    name_field: str
    lang: str = Field(default="en", max_length=8)
    alias_type: AliasType = AliasType.HISTORICAL
    valid_on_field: str | None = None
    source_note: str | None = None


class QaSpec(_Strict):
    child_outside_parent_ratio: float = Field(default=0.001, ge=0, le=1)
    sibling_overlap_m2: float = Field(default=10_000, ge=0)
    parent_gap_ratio: float = Field(default=0.001, ge=0, le=1)
    area_mismatch_ratio: float = Field(default=0.01, ge=0, le=1)


class BoundaryManifest(_Strict):
    is_demo: bool = Field(
        description="True for synthetic demonstration data. Demo data is never official."
    )
    source: SourceSpec
    dataset: DatasetSpec
    governance: GovernanceSpec = Field(default_factory=GovernanceSpec)
    boundary_version: BoundaryVersionSpec
    archive: Path | None = Field(
        default=None,
        description="Preserved source archive (zip); layer paths then name members inside it",
    )
    code_system: CodeSystem = CodeSystem.SOURCE_NATIVE
    layers: list[LayerSpec] = Field(min_length=1)
    aliases: list[AliasLayerSpec] = Field(default_factory=list)
    qa: QaSpec = Field(default_factory=QaSpec)

    @model_validator(mode="after")
    def _layers_are_hierarchical(self) -> Self:
        levels = [layer.level for layer in self.layers]
        if len(set(levels)) != len(levels):
            raise ValueError("each administrative level may appear only once")
        expected = list(AdminLevel)[: len(levels)]
        if levels != expected:
            raise ValueError(
                "layers must be listed top-down without gaps, e.g. [division, district, upazila]"
            )
        if self.is_demo:
            self.code_system = CodeSystem.DEMO
        elif self.code_system is CodeSystem.DEMO:
            raise ValueError("code_system 'demo' is reserved for demo manifests")
        return self

    @classmethod
    def load(cls, path: Path) -> "BoundaryManifest":
        manifest = cls.model_validate_json(path.read_text(encoding="utf-8"))
        base = path.parent
        if manifest.archive is not None:
            if not manifest.archive.is_absolute():
                manifest.archive = (base / manifest.archive).resolve()
        else:
            for layer in manifest.layers:
                if not layer.path.is_absolute():
                    layer.path = (base / layer.path).resolve()
            for alias in manifest.aliases:
                if not alias.path.is_absolute():
                    alias.path = (base / alias.path).resolve()
        ev = manifest.governance.license_evidence
        if ev is not None and not ev.is_absolute():
            manifest.governance.license_evidence = (base / ev).resolve()
        return manifest

    def input_files(self) -> list[Path]:
        """Files whose bytes define the input (checksummed)."""
        if self.archive is not None:
            return [self.archive]
        return [layer.path for layer in self.layers] + [a.path for a in self.aliases]

    def read_member(self, path: Path) -> bytes:
        """Read a layer file, from the archive when one is declared (never extracted to disk)."""
        if self.archive is None:
            return path.read_bytes()
        with zipfile.ZipFile(self.archive) as zf:
            return zf.read(str(path))
