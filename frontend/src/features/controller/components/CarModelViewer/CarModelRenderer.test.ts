// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as THREE from "three";
import { CarModelRenderer } from "@/features/controller/components/CarModelViewer/CarModelRenderer";
import type { RobotModelSettings } from "@/features/settings/interface";

const { loadCadModel, disposeRenderer, disposeControls, renderFrame } =
  vi.hoisted(() => ({
    loadCadModel: vi.fn(),
    renderFrame: vi.fn(),
    disposeRenderer: vi.fn(),
    disposeControls: vi.fn(),
  }));
vi.mock("three", async (importOriginal) => ({
  ...(await importOriginal<typeof import("three")>()),
  WebGLRenderer: class {
    domElement = document.createElement("canvas");
    render = renderFrame;
    setSize = vi.fn();
    setPixelRatio = vi.fn();
    dispose = disposeRenderer;
  },
}));
vi.mock("three/examples/jsm/controls/OrbitControls.js", () => ({
  OrbitControls: class {
    addEventListener = vi.fn();
    dispose = disposeControls;
  },
}));
vi.mock(
  "@/features/controller/components/CarModelViewer/robotModel",
  async (importOriginal) => ({
    ...(await importOriginal<
      typeof import("@/features/controller/components/CarModelViewer/robotModel")
    >()),
    loadCadModel,
  }),
);
const preferences: RobotModelSettings = {
  model: "rc_robot",
  ai_hat: true,
  servo_driver_hat: true,
  motor_driver_hat: true,
  gpio_expansion_board: true,
};
const createCadModel = () =>
  Object.assign(new THREE.Group(), { updatePose: vi.fn() });

describe("robot viewer model lifecycle", () => {
  let renderer: CarModelRenderer;
  let container: HTMLDivElement;
  beforeEach(() => {
    vi.clearAllMocks();
    vi.stubGlobal(
      "requestAnimationFrame",
      vi.fn(() => 42),
    );
    vi.stubGlobal("cancelAnimationFrame", vi.fn());
    container = document.createElement("div");
    renderer = new CarModelRenderer(container, { width: 400, height: 300 });
  });
  afterEach(() => {
    renderer.dispose();
    vi.unstubAllGlobals();
  });

  it("discards a delayed CAD load after selecting the primitive model", async () => {
    let complete: (model: THREE.Group) => void = () => {};
    loadCadModel.mockReturnValue(
      new Promise<THREE.Group>((resolve) => {
        complete = resolve;
      }),
    );
    const pending = renderer.setModel(preferences);
    await renderer.setModel({ ...preferences, model: "primitive" });
    const model = new THREE.Group();
    const geometry = new THREE.BoxGeometry();
    const dispose = vi.spyOn(geometry, "dispose");
    model.add(new THREE.Mesh(geometry, new THREE.MeshPhongMaterial()));
    complete(model);
    expect(await pending).toBe(false);
    expect(model.parent).toBeNull();
    expect(dispose).toHaveBeenCalledOnce();
    expect(renderer.cameraObject.children[0].visible).toBe(true);
  });

  it("keeps the current CAD model visible until its replacement is ready", async () => {
    const current = createCadModel();
    loadCadModel.mockResolvedValueOnce(current);
    await renderer.setModel(preferences);
    let complete: (model: THREE.Group) => void = () => {};
    loadCadModel.mockReturnValueOnce(
      new Promise<THREE.Group>((resolve) => {
        complete = resolve;
      }),
    );
    const pending = renderer.setModel({ ...preferences, ai_hat: false });
    expect(current.parent).toBe(renderer.cameraObject);
    expect(renderer.cameraObject.children[0].visible).toBe(false);
    const replacement = createCadModel();
    complete(replacement);
    expect(await pending).toBe(true);
    expect(current.parent).toBeNull();
    expect(replacement.parent).toBe(renderer.cameraObject);
  });

  it("renders the selected model and its pose before loading resolves", async () => {
    const model = createCadModel();
    loadCadModel.mockResolvedValueOnce(model);
    renderer.updatePan(30);
    const count = renderFrame.mock.calls.length;

    expect(await renderer.setModel(preferences)).toBe(true);
    expect(model.updatePose).toHaveBeenCalledWith(
      expect.objectContaining({ pan: 30 }),
    );
    expect(renderFrame).toHaveBeenCalledTimes(count + 1);

    await renderer.setModel({ ...preferences, model: "primitive" });
    expect(renderFrame).toHaveBeenCalledTimes(count + 2);
    expect(renderer.cameraObject.children[0].visible).toBe(true);
  });

  it("animates CAD telemetry and stops redrawing when stationary", async () => {
    const updatePose = vi.fn();
    loadCadModel.mockResolvedValue(
      Object.assign(new THREE.Group(), { updatePose }),
    );
    await renderer.setModel(preferences);
    renderer.updateSpeed(100);
    renderer.updateDirection(1);
    renderer.updatePan(30);
    renderer.updateTilt(-15);
    renderer.updateServoDir(20);
    renderer.updateDistance(40);
    const animate = vi.mocked(requestAnimationFrame).mock.calls[0][0];
    animate(0);
    const count = renderFrame.mock.calls.length;
    animate(16);
    expect(renderFrame).toHaveBeenCalledTimes(count + 1);
    expect(updatePose).toHaveBeenLastCalledWith({
      pan: 30,
      tilt: -15,
      steering: 20,
      distance: 40,
      wheelRotation: (200 / 60) * Math.PI * 2 * 0.016,
    });
    renderer.updateSpeed(0);
    renderer.updateDirection(0);
    animate(32);
    animate(48);
    expect(renderFrame).toHaveBeenCalledTimes(count + 2);
    renderer.setSize(500, 400);
    animate(64);
    expect(renderFrame).toHaveBeenCalledTimes(count + 3);
  });

  it("keeps the primitive visible if CAD loading fails", async () => {
    loadCadModel.mockRejectedValue(new Error("unavailable"));
    expect(await renderer.setModel(preferences)).toBe(false);
    expect(renderer.cameraObject.children[0].visible).toBe(true);
  });

  it("releases a loaded CAD model and stops rendering on unmount", async () => {
    const model = createCadModel();
    const geometry = new THREE.BoxGeometry();
    const dispose = vi.spyOn(geometry, "dispose");
    model.add(new THREE.Mesh(geometry, new THREE.MeshPhongMaterial()));
    loadCadModel.mockResolvedValue(model);
    expect(await renderer.setModel(preferences)).toBe(true);
    expect(renderer.cameraObject.children[0].visible).toBe(false);
    renderer.dispose();
    renderer.dispose();
    expect(dispose).toHaveBeenCalledOnce();
    expect(cancelAnimationFrame).toHaveBeenCalledWith(42);
    expect(disposeRenderer).toHaveBeenCalledOnce();
    expect(disposeControls).toHaveBeenCalledOnce();
    expect(container.children).toHaveLength(0);
  });
});
