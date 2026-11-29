// @vitest-environment jsdom

import PrimeVue from "primevue/config";
import { createPinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createApp, h, nextTick, ref, type App } from "vue";
import CarModelViewer from "@/features/controller/components/CarModelViewer/CarModelViewer.vue";
import { CarModelRenderer } from "@/features/controller/components/CarModelViewer/CarModelRenderer";
import { useControllerStore } from "@/features/controller/store";
import { useSettingsStore } from "@/features/settings/stores";
import type { RobotModelSettings } from "@/features/settings/interface";

const { setModel } = vi.hoisted(() => ({
  setModel: vi.fn<(settings: RobotModelSettings) => Promise<boolean>>(),
}));

vi.mock(
  "@/features/controller/components/CarModelViewer/CarModelRenderer",
  () => ({
    CarModelRenderer: vi.fn(
      class {
        camera = {
          position: { set: vi.fn() },
          updateProjectionMatrix: vi.fn(),
        };
        cameraObject = { rotation: { x: 0, y: 0 } };
        setModel = setModel;
        setSize = vi.fn();
        setZoom = vi.fn();
        updateDirection = vi.fn();
        updatePan = vi.fn();
        updateTilt = vi.fn();
        updateDistance = vi.fn();
        updateServoDir = vi.fn();
        updateSpeed = vi.fn();
        dispose = vi.fn();

        constructor(root: HTMLElement) {
          root.append(document.createElement("canvas"));
        }
      },
    ),
  }),
);

const mountedApps: { app: App; container: HTMLElement }[] = [];

beforeEach(() => {
  vi.clearAllMocks();
  setModel.mockReset().mockResolvedValue(true);
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe = vi.fn();
      unobserve = vi.fn();
    },
  );
});

afterEach(() => {
  mountedApps.splice(0).forEach(({ app, container }) => {
    app.unmount();
    container.remove();
  });
  vi.unstubAllGlobals();
});

const mountViewer = (
  model: RobotModelSettings["model"] = "rc_robot",
  loaded = true,
) => {
  const pinia = createPinia();
  const settings = useSettingsStore(pinia);
  settings.loaded = loaded;
  settings.data.robot_model.model = model;
  const zoom = ref(10);
  const container = document.createElement("div");
  const app = createApp(() => h(CarModelViewer, { zoom: zoom.value }));
  app.use(pinia);
  app.use(PrimeVue, { unstyled: true });
  document.body.append(container);
  app.mount(container);
  mountedApps.push({ app, container });
  return {
    container,
    settings,
    zoom,
    controller: useControllerStore(pinia),
    canvas: container.querySelector("canvas")!,
  };
};

const deferModel = () => {
  let resolve: (loaded: boolean) => void = () => {};
  const promise = new Promise<boolean>((complete) => {
    resolve = complete;
  });
  return { promise, resolve };
};

const flushViewer = async () => {
  await nextTick();
  await nextTick();
};

describe("robot viewer loading", () => {
  it("shows only a spinner until CAD is ready, preserving the canvas", async () => {
    const pending = deferModel();
    setModel.mockReturnValueOnce(pending.promise);
    const { container, canvas } = mountViewer();

    expect(canvas.parentElement?.classList.contains("invisible")).toBe(true);
    expect(
      container
        .querySelector('[role="progressbar"]')
        ?.getAttribute("aria-label"),
    ).toBe("Loading robot model");
    expect(container.textContent).toBe("");
    await flushViewer();
    expect(setModel).toHaveBeenCalledOnce();
    expect(container.firstElementChild?.getAttribute("aria-busy")).toBe("true");

    pending.resolve(true);
    await flushViewer();
    expect(container.querySelector('[role="progressbar"]')).toBeNull();
    expect(canvas.parentElement?.classList.contains("invisible")).toBe(false);
    expect(container.firstElementChild?.getAttribute("aria-busy")).toBe(
      "false",
    );
    expect(container.querySelector("canvas")).toBe(canvas);
    expect(CarModelRenderer).toHaveBeenCalledOnce();
  });

  it("waits for saved settings before selecting a model", async () => {
    const pending = deferModel();
    setModel.mockReturnValueOnce(pending.promise);
    const { settings, canvas } = mountViewer("primitive", false);
    await flushViewer();
    expect(setModel).not.toHaveBeenCalled();
    expect(canvas.parentElement?.classList.contains("invisible")).toBe(true);

    settings.data.robot_model.model = "rc_robot";
    settings.loaded = true;
    await flushViewer();
    expect(setModel).toHaveBeenCalledExactlyOnceWith(settings.data.robot_model);
    expect(canvas.parentElement?.classList.contains("invisible")).toBe(true);
    pending.resolve(true);
    await flushViewer();
  });

  it("ignores unrelated updates and equivalent settings replacements during and after loading", async () => {
    const pending = deferModel();
    setModel.mockReturnValueOnce(pending.promise);
    const { settings, controller, zoom, container, canvas } = mountViewer();
    await flushViewer();

    settings.data.general.show_player = false;
    settings.saving = true;
    controller.speed = 50;
    controller.camPan = 30;
    zoom.value = 15;
    settings.data = {
      ...settings.data,
      robot_model: { ...settings.data.robot_model },
    };
    await flushViewer();
    expect(setModel).toHaveBeenCalledOnce();

    pending.resolve(true);
    await flushViewer();
    settings.data = {
      ...settings.data,
      robot_model: { ...settings.data.robot_model },
    };
    await flushViewer();
    expect(setModel).toHaveBeenCalledOnce();
    expect(CarModelRenderer).toHaveBeenCalledOnce();
    expect(container.querySelector("canvas")).toBe(canvas);
    expect(container.querySelector('[role="progressbar"]')).toBeNull();
  });

  it("loads a changed CAD HAT combination once per Vue update", async () => {
    const { settings, container, canvas } = mountViewer();
    await flushViewer();
    const pending = deferModel();
    setModel.mockReturnValueOnce(pending.promise);
    settings.data.robot_model.ai_hat = false;
    settings.data.robot_model.motor_driver_hat = false;
    await flushViewer();

    expect(setModel).toHaveBeenCalledTimes(2);
    expect(setModel).toHaveBeenLastCalledWith(settings.data.robot_model);
    expect(setModel.mock.calls[0][0].ai_hat).toBe(true);
    expect(canvas.parentElement?.classList.contains("invisible")).toBe(true);
    expect(container.querySelector('[role="progressbar"]')).not.toBeNull();
    pending.resolve(true);
    await flushViewer();
    expect(canvas.parentElement?.classList.contains("invisible")).toBe(false);
  });

  it("shows the primitive without loading CAD when HAT preferences change", async () => {
    const { settings, container, canvas } = mountViewer("primitive");
    await flushViewer();
    settings.data.robot_model.ai_hat = false;
    settings.data.robot_model.servo_driver_hat = false;
    await flushViewer();

    expect(setModel).toHaveBeenCalledOnce();
    expect(container.querySelector('[role="progressbar"]')).toBeNull();
    expect(canvas.parentElement?.classList.contains("invisible")).toBe(false);
  });

  it("keeps the spinner for the latest request when an older load completes", async () => {
    const first = deferModel();
    const second = deferModel();
    setModel
      .mockReturnValueOnce(first.promise)
      .mockReturnValueOnce(second.promise);
    const { settings, container, canvas } = mountViewer();
    await flushViewer();
    settings.data.robot_model.ai_hat = false;
    await flushViewer();

    first.resolve(false);
    await flushViewer();
    expect(container.querySelector('[role="progressbar"]')).not.toBeNull();
    expect(canvas.parentElement?.classList.contains("invisible")).toBe(true);
    expect(container.textContent).toBe("");

    second.resolve(true);
    await flushViewer();
    expect(container.querySelector('[role="progressbar"]')).toBeNull();
    expect(canvas.parentElement?.classList.contains("invisible")).toBe(false);
  });

  it("ignores a pending CAD result after switching to the primitive", async () => {
    const pending = deferModel();
    setModel.mockReturnValueOnce(pending.promise);
    const { settings, container, canvas } = mountViewer();
    await flushViewer();
    settings.data.robot_model.model = "primitive";
    await flushViewer();
    pending.resolve(false);
    await flushViewer();

    expect(container.querySelector('[role="progressbar"]')).toBeNull();
    expect(canvas.parentElement?.classList.contains("invisible")).toBe(false);
    expect(container.textContent).toBe("");
  });

  it("reveals the fallback and reports a failed load", async () => {
    setModel.mockResolvedValueOnce(false);
    const { container, canvas } = mountViewer();
    await flushViewer();

    expect(container.querySelector('[role="progressbar"]')).toBeNull();
    expect(canvas.parentElement?.classList.contains("invisible")).toBe(false);
    expect(container.querySelector('[role="status"]')?.textContent).toContain(
      "CAD model unavailable",
    );
  });
});
