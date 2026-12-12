import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { Project } from "@/types/common";
import ProjectSwitcher from "../ProjectSwitcher";

describe("ProjectSwitcher all-Projects view", () => {
  it("offers an all-Projects scope while preserving real owned Project choices", () => {
    const onPick = vi.fn();
    render(
      <ProjectSwitcher
        label="Claude Research"
        scope={{
          currentId: "project-1",
          onPick,
          projects: [
            { id: "project-1", name: "Claude Research", icon: "🧭" },
            { id: "archived", name: "Old Project", archivedAt: "2026-01-01T00:00:00Z" },
          ] as Project[],
        }}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: /Claude Research/ }));
    const menu = screen.getByRole("menu", { name: "Switch project" });
    expect(within(menu).getByRole("menuitemradio", { name: "All Projects" })).toBeInTheDocument();
    expect(within(menu).getByRole("menuitemradio", { name: "Claude Research" })).toHaveAttribute("aria-checked", "true");
    expect(within(menu).queryByRole("menuitemradio", { name: "Old Project" })).not.toBeInTheDocument();

    fireEvent.click(within(menu).getByRole("menuitemradio", { name: "All Projects" }));
    expect(onPick).toHaveBeenCalledWith("__all_projects__");
  });
});
