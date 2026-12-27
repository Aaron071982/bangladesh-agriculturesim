"""Official Copernicus DEM GLO-30 catalogue and gated acquisition.

Catalogue search is public. Product download requires a Copernicus Data Space Ecosystem
account registered for Copernicus Contributing Missions (CCM). Credentials are read from
the environment and never logged. This module does not scrape, invent approvals, or set
approved_public.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

from app.config import Settings
from app.etl.fsutil import AcquisitionError, assert_space, sha256_file

CATALOGUE_URL = "https://catalogue.dataspace.copernicus.eu/odata/v1/Products"
TOKEN_URL = (
    "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
)
DOWNLOAD_URL = "https://download.dataspace.copernicus.eu/odata/v1/Products({id})/$value"
LICENSE_URL = (
    "https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/DEM/resources/"
    "license/License-COPDEM-30.pdf"
)
LICENSE_NAME = "Licence for Copernicus DEM instance COP-DEM-GLO-30-F"
PRODUCT_TYPE = "SAR_DGE_30_A4AD"
DATASET_FULL = "COP-DEM_GLO-30-DGED"
# Processing buffer around the COD-AB clip, in degrees. Documented, not a national inventory.
BUFFER_DEG = 0.05
USER_AGENT = "bdtwin-copernicus/2d"
PILOT_DISTRICT_CODE = "BD2003"
PILOT_DISTRICT_NAME = "Bandarban"
PILOT_REASON = (
    "Chittagong Hill Tracts district with existing COD-AB geometry, WorldCover and "
    "HydroRIVERS coverage, high relief, and a compact footprint for a storage-limited pilot. "
    "One district is not a national terrain validation."
)


@dataclass(frozen=True)
class CopernicusProduct:
    product_id: str
    name: str
    grid_id: str | None
    content_length: int
    dataset: str | None
    edition: str | None
    checksum: str | None
    checksum_algorithm: str | None
    west: float | None
    south: float | None
    east: float | None
    north: float | None


def copernicus_root(data_root: Path) -> Path:
    return data_root / "raw" / "copernicus-dem-glo30"


def evidence_dir(data_root: Path) -> Path:
    return copernicus_root(data_root) / "evidence"


def _attr_map(item: dict[str, Any]) -> dict[str, Any]:
    return {
        row.get("Name"): row.get("Value") for row in item.get("Attributes") or [] if row.get("Name")
    }


def _bbox(item: dict[str, Any]) -> tuple[float | None, float | None, float | None, float | None]:
    geom = item.get("GeoFootprint") or {}
    coords = ((geom.get("coordinates") or [[]])[0]) if geom.get("type") == "Polygon" else []
    if not coords:
        return None, None, None, None
    xs = [p[0] for p in coords if len(p) >= 2]
    ys = [p[1] for p in coords if len(p) >= 2]
    return min(xs), min(ys), max(xs), max(ys)


def _checksum(item: dict[str, Any]) -> tuple[str | None, str | None]:
    entries = item.get("Checksum") or []
    if not isinstance(entries, list) or not entries:
        return None, None
    first = entries[0]
    if not isinstance(first, dict):
        return None, None
    return (
        str(first.get("Value")).lower() if first.get("Value") else None,
        str(first.get("Algorithm")) if first.get("Algorithm") else None,
    )


def parse_product(item: dict[str, Any]) -> CopernicusProduct:
    attrs = _attr_map(item)
    west, south, east, north = _bbox(item)
    digest, algo = _checksum(item)
    dataset = attrs.get("dataset")
    edition = None
    if isinstance(dataset, str) and "/" in dataset:
        edition = dataset.split("/", 1)[1]
    return CopernicusProduct(
        product_id=str(item.get("Id") or ""),
        name=str(item.get("Name") or ""),
        grid_id=str(attrs["gridId"]) if attrs.get("gridId") else None,
        content_length=int(item.get("ContentLength") or 0),
        dataset=str(dataset) if dataset else None,
        edition=edition,
        checksum=digest,
        checksum_algorithm=algo,
        west=west,
        south=south,
        east=east,
        north=north,
    )


def clip_bbox(clip: Any, buffer_deg: float = BUFFER_DEG) -> tuple[float, float, float, float]:
    minx, miny, maxx, maxy = clip.bounds
    return minx - buffer_deg, miny - buffer_deg, maxx + buffer_deg, maxy + buffer_deg


def catalogue_filter(west: float, south: float, east: float, north: float) -> str:
    ring = f"{west} {south},{east} {south},{east} {north},{west} {north},{west} {south}"
    return (
        "Attributes/OData.CSC.StringAttribute/any(att:att/Name eq 'productType' "
        f"and att/OData.CSC.StringAttribute/Value eq '{PRODUCT_TYPE}') and "
        f"OData.CSC.Intersects(area=geography'SRID=4326;POLYGON(({ring}))')"
    )


def enumerate_catalogue(
    west: float,
    south: float,
    east: float,
    north: float,
    *,
    timeout: float = 45.0,
    max_pages: int = 8,
) -> list[CopernicusProduct]:
    filt = catalogue_filter(west, south, east, north)
    url = f"{CATALOGUE_URL}?$filter={quote(filt)}&$top=50&$expand=Attributes"
    products: list[CopernicusProduct] = []
    pages = 0
    with httpx.Client(
        follow_redirects=True, timeout=timeout, headers={"User-Agent": USER_AGENT}
    ) as client:
        while url and pages < max_pages:
            response = client.get(url)
            if response.status_code >= 400:
                raise AcquisitionError(f"CDSE catalogue HTTP {response.status_code}")
            body = response.json()
            for item in body.get("value") or []:
                parsed = parse_product(item)
                if parsed.product_id:
                    products.append(parsed)
            url = body.get("@odata.nextLink")
            pages += 1
        if url:
            raise AcquisitionError(
                f"CDSE catalogue truncated after {pages} pages; @odata.nextLink is still set"
            )
    return products


def unique_grid_ids(products: list[CopernicusProduct]) -> list[str]:
    return sorted({p.grid_id for p in products if p.grid_id})


def latest_by_grid(products: list[CopernicusProduct]) -> list[CopernicusProduct]:
    """Keep the lexicographically latest edition per 1° cell. Catalogue may list several years."""
    chosen: dict[str, CopernicusProduct] = {}
    for product in products:
        if not product.grid_id:
            continue
        current = chosen.get(product.grid_id)
        if current is None or (product.edition or "") > (current.edition or ""):
            chosen[product.grid_id] = product
    return [chosen[key] for key in sorted(chosen)]


def acquire_license_evidence(data_root: Path) -> dict[str, object]:
    dest = evidence_dir(data_root) / "License-COPDEM-30.pdf"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        return {
            "path": str(dest),
            "reused": True,
            "sha256": sha256_file(dest),
            "bytes": dest.stat().st_size,
            "url": LICENSE_URL,
            "license_name": LICENSE_NAME,
        }
    assert_space(dest.parent, 2_000_000, reserve=64 * 1024**2)
    with httpx.Client(
        follow_redirects=True, timeout=60.0, headers={"User-Agent": USER_AGENT}
    ) as client:
        response = client.get(LICENSE_URL)
        if response.status_code >= 400:
            raise AcquisitionError(f"licence PDF HTTP {response.status_code} from {LICENSE_URL}")
        dest.write_bytes(response.content)
    note = evidence_dir(data_root) / "LICENSE_NOTE.txt"
    note.write_text(
        f"{LICENSE_NAME}\nOfficial text: {LICENSE_URL}\n"
        "GLO-30 download on CDSE additionally requires CCM registration.\n"
        "This platform does not set approved_public for terrain.\n",
        encoding="utf-8",
    )
    return {
        "path": str(dest),
        "reused": False,
        "sha256": sha256_file(dest),
        "bytes": dest.stat().st_size,
        "url": LICENSE_URL,
        "license_name": LICENSE_NAME,
    }


def _credentials(settings: Settings) -> tuple[str, str]:
    user = (settings.cdse_username or "").strip()
    password = (settings.cdse_password or "").strip()
    if not user or not password:
        raise AcquisitionError(
            "Copernicus DEM download is blocked: CDSE_USERNAME and CDSE_PASSWORD are not set, "
            "and GLO-30 additionally requires Copernicus Contributing Missions (CCM) "
            "registration. Catalogue enumeration is public; product bytes were not fetched. "
            "Do not scrape alternative hosts."
        )
    return user, password


def request_access_token(settings: Settings) -> str:
    user, password = _credentials(settings)
    with httpx.Client(timeout=30.0) as client:
        response = client.post(
            TOKEN_URL,
            data={
                "grant_type": "password",
                "client_id": "cdse-public",
                "username": user,
                "password": password,
            },
        )
    if response.status_code >= 400:
        raise AcquisitionError(
            f"CDSE token request refused (HTTP {response.status_code}). "
            "Credentials are not logged. CCM registration may still be required."
        )
    token = response.json().get("access_token")
    if not isinstance(token, str) or not token:
        raise AcquisitionError("CDSE token response did not include access_token")
    return token


def acquire_copernicus(
    data_root: Path,
    clip: Any,
    settings: Settings,
    *,
    download: bool = True,
    grid_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Enumerate official products. Download only when credentials exist and download=True."""
    west, south, east, north = clip_bbox(clip)
    products = enumerate_catalogue(west, south, east, north)
    if grid_ids:
        wanted = set(grid_ids)
        products = [p for p in products if p.grid_id in wanted]
    snapshot = copernicus_root(data_root) / "catalogue" / "products.json"
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "queried_at": datetime.now(UTC).isoformat(),
        "product_type": PRODUCT_TYPE,
        "dataset_full": DATASET_FULL,
        "bbox": [west, south, east, north],
        "buffer_deg": BUFFER_DEG,
        "pilot_district": {
            "code": PILOT_DISTRICT_CODE,
            "name": PILOT_DISTRICT_NAME,
            "reason": PILOT_REASON,
        },
        "products": [asdict(p) for p in products],
        "grid_ids": unique_grid_ids(products),
        "latest_by_grid": [asdict(p) for p in latest_by_grid(products)],
        "bytes_if_downloaded": sum(p.content_length for p in products),
        "bytes_latest_edition": sum(p.content_length for p in latest_by_grid(products)),
    }
    snapshot.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    license_info = acquire_license_evidence(data_root)
    result: dict[str, Any] = {
        "catalogue": str(snapshot),
        "product_count": len(products),
        "grid_ids": unique_grid_ids(products),
        "license": license_info,
        "download": "not_attempted",
    }
    if not download:
        result["download"] = "skipped"
        return result
    try:
        token = request_access_token(settings)
    except AcquisitionError as exc:
        result["download"] = "blocked"
        result["blocked_reason"] = str(exc)
        return result
    if not products:
        result["download"] = "blocked"
        result["blocked_reason"] = "Catalogue returned no COP-DEM GLO-30 products for the clip."
        return result
    target = products[0]
    dest = copernicus_root(data_root) / "tiles" / f"{target.grid_id or target.product_id}.zip"
    dest.parent.mkdir(parents=True, exist_ok=True)
    assert_space(dest.parent, target.content_length)
    url = DOWNLOAD_URL.format(id=target.product_id)
    with httpx.Client(
        follow_redirects=True, timeout=300.0, headers={"Authorization": f"Bearer {token}"}
    ) as client:
        response = client.get(url)
    if response.status_code in {401, 403}:
        result["download"] = "blocked"
        result["blocked_reason"] = (
            f"CDSE refused the product download (HTTP {response.status_code}). "
            "GLO-30 requires CCM registration. Source bytes were not stored."
        )
        return result
    if response.status_code >= 400:
        raise AcquisitionError(
            f"CDSE download HTTP {response.status_code} for product {target.product_id}"
        )
    dest.write_bytes(response.content)
    result["download"] = "stored"
    result["stored_path"] = str(dest)
    result["stored_sha256"] = sha256_file(dest)
    result["product_id"] = target.product_id
    return result
