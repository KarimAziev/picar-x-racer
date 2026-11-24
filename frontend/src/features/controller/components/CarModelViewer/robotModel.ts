import * as THREE from "three";
import type { RobotModelSettings } from "@/features/settings/interface";

export function electronicsStackMask(settings: RobotModelSettings): number {
  return (
    Number(settings.ai_hat) |
    (Number(settings.servo_driver_hat) << 1) |
    (Number(settings.motor_driver_hat) << 2) |
    (Number(settings.gpio_expansion_board) << 3)
  );
}

export function disposeModel(root: THREE.Object3D) {
  const geometries = new Set<THREE.BufferGeometry>();
  const materials = new Set<THREE.Material>();
  root.traverse((object) => {
    if (object instanceof THREE.Mesh || object instanceof THREE.Line) {
      geometries.add(object.geometry);
      const entries = Array.isArray(object.material)
        ? object.material
        : [object.material];
      entries.forEach((material) => materials.add(material));
    }
  });
  geometries.forEach((geometry) => geometry.dispose());
  materials.forEach((material) => material.dispose());
  root.removeFromParent();
}

const modelUrl = (name: string) =>
  `${import.meta.env.BASE_URL}models/rc-robot/${name}.glb`;

export interface RobotPose {
  pan: number;
  tilt: number;
  steering: number;
  distance: number;
  wheelRotation: number;
}

export class CadRobotModel extends THREE.Group {
  private panJoint: THREE.Object3D;
  private tiltJoint: THREE.Object3D;
  private steeringJoints: THREE.Object3D[];
  private wheels: THREE.Object3D[];
  private distanceIndicator: THREE.Group;
  private distanceArrow: THREE.ArrowHelper;
  private distanceWall: THREE.Mesh<
    THREE.PlaneGeometry,
    THREE.MeshBasicMaterial
  >;

  constructor(assembly: THREE.Group, stack: THREE.Group, bodyLength: number) {
    super();
    const joint = (name: string) => {
      const node = assembly.getObjectByName(name);
      if (!node) throw new Error(`Missing CAD joint: ${name}`);
      return node;
    };
    this.panJoint = joint("pan");
    this.tiltJoint = joint("tilt");
    this.steeringJoints = [joint("steer-left"), joint("steer-right")];
    this.wheels = ["front-left", "front-right", "rear-left", "rear-right"].map(
      joint,
    );
    this.add(assembly, stack);
    const bounds = new THREE.Box3().setFromObject(this);
    prepareCadModel(this, bodyLength);

    this.distanceIndicator = new THREE.Group();
    this.distanceIndicator.name = "distance";
    this.distanceIndicator.position.set(0, bounds.max.y, bounds.min.z + 45);
    this.distanceArrow = new THREE.ArrowHelper(
      new THREE.Vector3(0, 1, 0),
      new THREE.Vector3(),
      1,
      0x33bb88,
      10,
      6,
    );
    this.distanceWall = new THREE.Mesh(
      new THREE.PlaneGeometry(120, 80),
      new THREE.MeshBasicMaterial({
        transparent: true,
        opacity: 0.15,
        side: THREE.DoubleSide,
        depthWrite: false,
      }),
    );
    this.distanceWall.rotation.x = Math.PI / 2;
    this.distanceIndicator.add(this.distanceArrow, this.distanceWall);
    this.distanceIndicator.visible = false;
    this.add(this.distanceIndicator);
  }

  updatePose(pose: RobotPose) {
    // Joints remain in CAD coordinates: Z up, X along the wheel axles.
    this.panJoint.rotation.z = THREE.MathUtils.degToRad(-pose.pan);
    this.tiltJoint.rotation.x = THREE.MathUtils.degToRad(pose.tilt);
    this.steeringJoints.forEach((joint) => {
      joint.rotation.z = THREE.MathUtils.degToRad(-pose.steering);
    });
    this.wheels.forEach((wheel) => {
      wheel.rotation.x = -pose.wheelRotation;
    });
    this.distanceIndicator.visible =
      Number.isFinite(pose.distance) && pose.distance > 0;
    if (this.distanceIndicator.visible) {
      const millimetres = pose.distance * 10;
      const color = new THREE.Color().setHSL(
        Math.min(pose.distance / 100, 1) / 3,
        0.8,
        0.5,
      );
      this.distanceArrow.setLength(
        millimetres,
        Math.min(10, millimetres / 4),
        6,
      );
      this.distanceArrow.setColor(color);
      this.distanceWall.position.y = millimetres;
      this.distanceWall.material.color.copy(color);
    }
  }
}

export async function loadCadModel(
  settings: RobotModelSettings,
  bodyLength: number,
) {
  const { GLTFLoader } =
    await import("three/examples/jsm/loaders/GLTFLoader.js");
  const loader = new GLTFLoader();
  const results = await Promise.allSettled([
    loader.loadAsync(modelUrl("chassis")),
    loader.loadAsync(modelUrl(`stack-${electronicsStackMask(settings)}`)),
  ]);
  const root = new THREE.Group();
  results.forEach((result) => {
    if (result.status === "fulfilled") root.add(result.value.scene);
  });
  if (results.some((result) => result.status === "rejected")) {
    disposeModel(root);
    throw new Error("Unable to load the CAD model assets.");
  }
  try {
    const [assembly, stack] = root.children;
    if (!(assembly instanceof THREE.Group) || !(stack instanceof THREE.Group))
      throw new Error("Invalid CAD model assets.");
    return new CadRobotModel(assembly, stack, bodyLength);
  } catch (error) {
    disposeModel(root);
    throw error;
  }
}

export function prepareCadModel(root: THREE.Group, bodyLength: number) {
  // CAD uses millimetres with Z up and the front toward +Y.
  root.rotation.set(-Math.PI / 2, Math.PI, 0, "YXZ");
  root.updateMatrixWorld(true);
  const bounds = new THREE.Box3().setFromObject(root);
  const center = bounds.getCenter(new THREE.Vector3());
  const scale = bodyLength / bounds.getSize(new THREE.Vector3()).z;
  root.scale.setScalar(scale);
  root.position.copy(center.multiplyScalar(-scale));
}
