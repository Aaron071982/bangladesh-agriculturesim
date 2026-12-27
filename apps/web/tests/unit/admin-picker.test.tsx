import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { describe, expect, it, vi } from "vitest";

import { AdminPicker } from "@/features/map/AdminPicker";
import { AdminSearch } from "@/features/map/AdminSearch";
import type { AdminUnit, SearchHit } from "@/lib/api/schemas";

function district(code: string, name: string): AdminUnit {
  return {
    code,
    name_en: name,
    name_bn: null,
    name_bn_available: false,
    level: "district",
    parent: { code: "BD20", name_en: "Chattogram", level: "division" },
    boundary_version: "cod-ab-bgd-v03",
    has_geometry: true,
    children_count: 1,
    is_demo: false,
    entity_id: null,
    bbox: null,
    centroid: null,
    codes: [],
    aliases: [],
  };
}

const hit: SearchHit = {
  code: "BD2003",
  name_en: "Bandarban",
  name_bn: null,
  name_bn_available: false,
  level: "district",
  parent: { code: "BD20", name_en: "Chattogram", level: "division" },
  boundary_version: "cod-ab-bgd-v03",
  matched_on: "name_en",
  matched_value: "Bandarban",
  is_demo: false,
};

describe("district listbox", () => {
  it("exposes options as children of the listbox and moves focus with arrows", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    const { container } = render(
      <>
        <h2 id="district-list-heading">Districts</h2>
        <AdminPicker
          units={[district("BD2003", "Bandarban"), district("BD2022", "Cox's Bazar")]}
          selectedCode="BD2003"
          labelledBy="district-list-heading"
          onSelect={onSelect}
        />
      </>,
    );
    const list = screen.getByRole("listbox", { name: "Districts" });
    const options = screen.getAllByRole("option");
    const first = options[0];
    const second = options[1];
    expect(first).toBeDefined();
    expect(second).toBeDefined();
    if (!first || !second) return;
    expect(options).toHaveLength(2);
    expect(first).toHaveAttribute("aria-selected", "true");
    expect(list.contains(first)).toBe(true);
    first.focus();
    await user.keyboard("{ArrowDown}");
    expect(second).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(onSelect).toHaveBeenCalledWith("BD2022");

    const results = await axe.run(container, {
      runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"] },
    });
    expect(results.violations.map((item) => item.id)).toEqual([]);
  });

  it("announces an empty search result without an empty listbox", async () => {
    render(
      <AdminSearch query="zzzz" hits={[]} loading={false} onQueryChange={() => undefined} onSelect={() => undefined} />,
    );
    await waitFor(() => expect(screen.getByRole("combobox")).toBeInTheDocument());
    expect(screen.getByRole("status")).toHaveTextContent("No matching administrative units.");
    expect(screen.queryByRole("listbox")).toBeNull();
  });

  it("keeps search options inside the results listbox", async () => {
    const { container } = render(
      <AdminSearch
        query="Ban"
        hits={[hit]}
        loading={false}
        onQueryChange={() => undefined}
        onSelect={() => undefined}
      />,
    );
    await waitFor(() =>
      expect(screen.getByRole("listbox", { name: "Administrative search results" })).toBeVisible(),
    );
    const results = await axe.run(container, {
      runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"] },
    });
    expect(results.violations.map((item) => item.id)).toEqual([]);
  });
});
