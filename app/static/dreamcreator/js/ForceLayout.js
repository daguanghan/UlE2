import { THREE } from "./scene.js";

export class ForceLayout {
  constructor(options = {}) {
    this.centerForce = options.centerForce ?? 0.05;
    this.repelForce = options.repelForce ?? 100;
    this.damping = options.damping ?? 0.9;
    this.categoryForce = options.categoryForce ?? 0.04;
    this.maxSpeed = options.maxSpeed ?? 2.5;
    this.velocities = new Map();
  }

  sync(nodes) {
    const active = new Set(nodes.map((node) => node.uuid));
    nodes.forEach((node) => {
      if (!this.velocities.has(node.uuid)) {
        this.velocities.set(node.uuid, new THREE.Vector3());
      }
    });
    for (const key of this.velocities.keys()) {
      if (!active.has(key)) {
        this.velocities.delete(key);
      }
    }
  }

  update(nodes, delta) {
    if (!nodes || nodes.length === 0) {
      return;
    }
    this.sync(nodes);
    const dt = Math.min(delta, 0.05);

    const centroids = new Map();
    const counts = new Map();
    nodes.forEach((node) => {
      if (!node.visible) {
        return;
      }
      const type = node.userData?.data?.type || "other";
      const sum = centroids.get(type) || new THREE.Vector3();
      sum.add(node.position);
      centroids.set(type, sum);
      counts.set(type, (counts.get(type) || 0) + 1);
    });
    centroids.forEach((sum, type) => {
      const count = counts.get(type) || 1;
      sum.divideScalar(count);
      centroids.set(type, sum);
    });

    for (let i = 0; i < nodes.length; i += 1) {
      const nodeA = nodes[i];
      if (!nodeA.visible) {
        continue;
      }
      for (let j = i + 1; j < nodes.length; j += 1) {
        const nodeB = nodes[j];
        if (!nodeB.visible) {
          continue;
        }
        const diff = new THREE.Vector3().subVectors(nodeA.position, nodeB.position);
        const distanceSq = Math.max(1.0, diff.lengthSq());
        const force = this.repelForce / distanceSq;
        diff.normalize();
        const impulse = diff.multiplyScalar(force * dt);

        const stateA = nodeA.userData || {};
        const stateB = nodeB.userData || {};
        if (!stateA.fixed && !stateA.dragging) {
          this.velocities.get(nodeA.uuid).add(impulse);
        }
        if (!stateB.fixed && !stateB.dragging) {
          this.velocities.get(nodeB.uuid).sub(impulse);
        }
      }
    }

    nodes.forEach((node) => {
      if (!node.visible) {
        return;
      }
      const state = node.userData || {};
      if (state.fixed || state.dragging) {
        this.velocities.get(node.uuid).multiplyScalar(this.damping);
        return;
      }
      const velocity = this.velocities.get(node.uuid);
      const centerPull = node.position.clone().multiplyScalar(-this.centerForce * dt);
      velocity.add(centerPull);

      const type = state.data?.type || "other";
      const centroid = centroids.get(type);
      if (centroid) {
        const toCenter = centroid.clone().sub(node.position).multiplyScalar(this.categoryForce * dt);
        velocity.add(toCenter);
      }

      velocity.multiplyScalar(this.damping);
      if (velocity.length() > this.maxSpeed) {
        velocity.setLength(this.maxSpeed);
      }
      node.position.addScaledVector(velocity, dt);
    });
  }
}
