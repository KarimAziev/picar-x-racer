// @vitest-environment jsdom
import { createApp, h, nextTick, ref, type App } from "vue";
import PrimeVue from "primevue/config";
import Tooltip from "primevue/tooltip";
import { afterEach, describe, expect, it, vi } from "vitest";
import TooltipHelp from "@/ui/TooltipHelp.vue";

let app: App;
let root: HTMLDivElement;

afterEach(() => {
  app?.unmount();
  root?.remove();
});

describe("field help", () => {
  it("opens help on mobile without submitting its enclosing form", async () => {
    root = document.createElement("div");
    document.body.append(root);
    let submitted = false;
    app = createApp({
      render: () =>
        h(
          "form",
          {
            onSubmit: () => {
              submitted = true;
            },
          },
          [
            h(TooltipHelp, {
              label: "Exposure help",
              tooltip: "Start with Automatic exposure.",
            }),
          ],
        ),
    });
    app.use(PrimeVue, { unstyled: true });
    app.directive("tooltip", Tooltip);
    app.provide("isMobile", ref(true));
    app.mount(root);
    await nextTick();
    const button = root.querySelector<HTMLButtonElement>("button")!;
    expect(button.getAttribute("aria-label")).toBe("Exposure help");
    expect(button.type).toBe("button");
    button.focus();
    expect(document.activeElement).toBe(button);
    button.click();
    await nextTick();
    await vi.waitFor(() =>
      expect(button.getAttribute("aria-expanded")).toBe("true"),
    );
    const popup = document.querySelector('[data-pc-name="popover"]');
    expect(popup?.textContent).toContain("Start with Automatic exposure.");
    const enclosingDialogEscape = vi.fn();
    document.addEventListener("keydown", enclosingDialogEscape);
    button.dispatchEvent(
      new KeyboardEvent("keydown", {
        key: "Escape",
        code: "Escape",
        bubbles: true,
      }),
    );
    await nextTick();
    await vi.waitFor(() =>
      expect(button.getAttribute("aria-expanded")).toBe("false"),
    );
    expect(enclosingDialogEscape).not.toHaveBeenCalled();
    document.removeEventListener("keydown", enclosingDialogEscape);
    expect(document.activeElement).toBe(button);
    expect(submitted).toBe(false);
  });
});
