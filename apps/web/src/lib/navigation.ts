export type NavStatus = "available" | "placeholder";

export interface NavItem {
  href: string;
  label: string;
  description: string;
  status: NavStatus;
}

export const NAV_ITEMS: readonly NavItem[] = [
  { href: "/", label: "National overview", description: "Platform dashboard", status: "available" },
  { href: "/map", label: "Map workspace", description: "2D national administrative map", status: "available" },
  {
    href: "/geography",
    label: "Administrative units",
    description: "Divisions, districts, upazilas",
    status: "available",
  },
  {
    href: "/crops",
    label: "Crop intelligence",
    description: "Rice trends, climate & forecasts",
    status: "available",
  },
  {
    href: "/economics",
    label: "Economics & finance",
    description: "WFP prices, forecasts, margin & NPV",
    status: "available",
  },
  {
    href: "/water",
    label: "Water, climate & soil",
    description: "FAO-56 irrigation, drought, flood & soil",
    status: "available",
  },
  {
    href: "/food-security",
    label: "Food security",
    description: "FAOSTAT national food balance & SSR",
    status: "available",
  },
  {
    href: "/scenarios",
    label: "Scenario lab",
    description: "Policy simulation & trade-off briefs",
    status: "available",
  },
  {
    href: "/analytics",
    label: "Advanced analytics",
    description: "Alerts, drivers, timeline, LP & sensitivity",
    status: "available",
  },
  {
    href: "/datasets",
    label: "Data & provenance",
    description: "Dataset catalog and licences",
    status: "available",
  },
  { href: "/system", label: "System status", description: "Service health", status: "available" },
];

export function isActive(pathname: string, href: string): boolean {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}
