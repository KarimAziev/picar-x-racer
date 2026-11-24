import { describe, expect, it, vi } from "vitest";
import * as THREE from "three";
import {
  disposeModel,
  electronicsStackMask,
  prepareCadModel,
  CadRobotModel,
} from "@/features/controller/components/CarModelViewer/robotModel";

describe("CAD electronics stacks", () => {
  it("maps all 16 HAT combinations to distinct exported stacks", () => {
    const masks = Array.from({ length: 16 }, (_, mask) =>
      electronicsStackMask({
        model: "rc_robot",
        ai_hat: Boolean(mask & 1),
        servo_driver_hat: Boolean(mask & 2),
        motor_driver_hat: Boolean(mask & 4),
        gpio_expansion_board: Boolean(mask & 8),
      }),
    );
    expect(masks).toEqual(Array.from({ length: 16 }, (_, mask) => mask));
  });

  it("disposes shared geometry and materials once and detaches the model", () => {
    const geometry = new THREE.BoxGeometry();
    const material = new THREE.MeshPhongMaterial();
    const disposeGeometry = vi.spyOn(geometry, "dispose");
    const disposeMaterial = vi.spyOn(material, "dispose");
    const scene = new THREE.Scene();
    const root = new THREE.Group();
    root.add(
      new THREE.Mesh(geometry, material),
      new THREE.Mesh(geometry, [material]),
    );
    scene.add(root);
    disposeModel(root);
    expect(disposeGeometry).toHaveBeenCalledTimes(1);
    expect(disposeMaterial).toHaveBeenCalledTimes(1);
    expect(scene.children).toHaveLength(0);
  });
});

describe("CAD articulation", () => {
  function makeAssembly() {
    const assembly = new THREE.Group();
    const pan = new THREE.Group();
    pan.name = "pan";
    pan.position.set(0, 70, 2.5);
    const tilt = new THREE.Group();
    tilt.name = "tilt";
    tilt.position.set(-18, 12, 41);
    pan.add(tilt);
    assembly.add(pan, new THREE.Mesh(new THREE.BoxGeometry(200, 500, 150)));
    ["left", "right"].forEach((side, index) => {
      const steer = new THREE.Group();
      steer.name = `steer-${side}`;
      steer.position.set(index ? 100 : -100, 180, 0);
      const front = new THREE.Group();
      front.name = `front-${side}`;
      steer.add(front);
      const rear = new THREE.Group();
      rear.name = `rear-${side}`;
      rear.position.set(index ? 100 : -100, -180, 0);
      assembly.add(steer, rear);
    });
    return assembly;
  }

  it("turns the head around nested pivots and steers without moving wheel centers", () => {
    const model = new CadRobotModel(makeAssembly(), new THREE.Group(), 2.5);
    const wheel = model.getObjectByName("front-left")!;
    const before = wheel.getWorldPosition(new THREE.Vector3());
    const pan = model.getObjectByName("pan")!;
    const tilt = model.getObjectByName("tilt")!;
    const headBefore = tilt.getWorldPosition(new THREE.Vector3());
    model.updatePose({
      pan: 45,
      tilt: 20,
      steering: -30,
      distance: 25,
      wheelRotation: 1,
    });
    expect(tilt.parent).toBe(pan);
    expect(
      tilt.getWorldPosition(new THREE.Vector3()).distanceTo(headBefore),
    ).toBeGreaterThan(0.01);
    expect(
      wheel.getWorldPosition(new THREE.Vector3()).distanceTo(before),
    ).toBeCloseTo(0);
    expect(pan.rotation.z).toBeCloseTo(-Math.PI / 4);
    expect(tilt.rotation.x).toBeCloseTo(THREE.MathUtils.degToRad(20));
    expect(wheel.parent!.rotation.z).toBeCloseTo(Math.PI / 6);
    ["front-left", "front-right", "rear-left", "rear-right"].forEach((name) => {
      expect(model.getObjectByName(name)!.rotation.x).toBe(-1);
    });
    expect(model.getObjectByName("distance")!.visible).toBe(true);
    model.updatePose({
      pan: 0,
      tilt: 0,
      steering: 0,
      distance: 0,
      wheelRotation: -1,
    });
    expect(model.getObjectByName("distance")!.visible).toBe(false);
    expect(wheel.rotation.x).toBe(1);
    disposeModel(model);
  });

  it("rejects assets without the required joints", () => {
    expect(
      () => new CadRobotModel(new THREE.Group(), new THREE.Group(), 2.5),
    ).toThrow("Missing CAD joint: pan");
  });
});

describe("CAD coordinate conversion", () => {
  it("keeps the robot upright, points forward, and centers its full length", () => {
    const model = new THREE.Group();
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(200, 500, 150));
    mesh.position.set(0, -100, 60);
    model.add(mesh);
    prepareCadModel(model, 2.5);
    model.updateMatrixWorld(true);
    const up = new THREE.Vector3(0, 0, 1).applyQuaternion(model.quaternion);
    const forward = new THREE.Vector3(0, 1, 0).applyQuaternion(
      model.quaternion,
    );
    expect(up.y).toBeCloseTo(1);
    expect(forward.z).toBeCloseTo(1);
    const bounds = new THREE.Box3().setFromObject(model);
    expect(bounds.getSize(new THREE.Vector3()).z).toBeCloseTo(2.5);
    expect(bounds.getCenter(new THREE.Vector3()).length()).toBeCloseTo(0);
    disposeModel(model);
  });
});
