"use client";

import { envelope, unitProfileSchema, type UnitProfile } from "@/lib/api/schemas";

import { useRevalidated, type Resource } from "./useRevalidated";

const profileEnvelope = envelope(unitProfileSchema);

/** The sourced profile of a district or upazila. Pass null for units that have none. */
export function useUnitProfile(code: string | null, boundaryVersion: string | null): Resource<UnitProfile> {
  const path =
    code && boundaryVersion
      ? `/admin-units/${encodeURIComponent(code)}/profile?${new URLSearchParams({ boundary_version: boundaryVersion })}`
      : null;
  return useRevalidated(path, profileEnvelope);
}
