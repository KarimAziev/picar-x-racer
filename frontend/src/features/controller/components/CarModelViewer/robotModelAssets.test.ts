/// <reference types="node" />
import { readFile } from "node:fs/promises";
import { describe, expect, it } from "vitest";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import {
  CadRobotModel,
  disposeModel,
} from "@/features/controller/components/CarModelViewer/robotModel";

async function loadAsset(name: string) {
  const bytes = await readFile(
    new URL(
      `../../../../../public/models/rc-robot/${name}.glb`,
      import.meta.url,
    ),
  );
  return (await new GLTFLoader().parseAsync(new Uint8Array(bytes).buffer, ""))
    .scene;
}

describe("bundled robot assets", () => {
  it("loads every electronics combination with an articulated chassis", async () => {
    const chassis = await loadAsset("chassis");
    const stacks = await Promise.all(
      Array.from({ length: 16 }, (_, mask) => loadAsset(`stack-${mask}`)),
    );
    const bounds = new THREE.Box3().setFromObject(chassis);
    expect(bounds.getSize(new THREE.Vector3()).y).toBeGreaterThan(400);
    expect(bounds.getSize(new THREE.Vector3()).y).toBeLessThan(450);
    const pan = chassis.getObjectByName("pan")!;
    const tilt = chassis.getObjectByName("tilt")!;
    expect(tilt.parent).toBe(pan);
    expect(chassis.getObjectByName("front-left")!.parent!.name).toBe(
      "steer-left",
    );
    expect(chassis.getObjectByName("front-right")!.parent!.name).toBe(
      "steer-right",
    );
    const left = chassis
      .getObjectByName("front-left")!
      .getWorldPosition(new THREE.Vector3());
    const right = chassis
      .getObjectByName("front-right")!
      .getWorldPosition(new THREE.Vector3());
    expect(left.x).toBeCloseTo(-right.x);
    expect(left.y).toBeCloseTo(right.y);
    expect(left.z).toBeCloseTo(right.z);
    expect(stacks[0].children.length).toBeGreaterThan(0);
    const bareStack = new THREE.Box3().setFromObject(stacks[0]);
    const fullStack = new THREE.Box3().setFromObject(stacks[15]);
    expect(fullStack.max.z - bareStack.max.z).toBeGreaterThan(20);
    stacks.forEach((stack) => {
      const model = new CadRobotModel(chassis.clone(true), stack, 2.5);
      model.updatePose({
        pan: 30,
        tilt: -20,
        steering: 25,
        distance: 15,
        wheelRotation: 1,
      });
      expect(new THREE.Box3().setFromObject(model).isEmpty()).toBe(false);
      disposeModel(model);
    });
    disposeModel(chassis);
  });
});
