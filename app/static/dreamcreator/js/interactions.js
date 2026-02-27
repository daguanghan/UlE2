import { THREE } from "./scene.js";

export class InteractionManager {
  constructor(scene, nodeManager, onSelect) {
    this.scene = scene;
    this.nodeManager = nodeManager;
    this.onSelect = onSelect;
    this.raycaster = new THREE.Raycaster();
    this.mouse = new THREE.Vector2();
    this.hovered = null;
    this.dragging = false;

    this.bindEvents();
  }

  bindEvents() {
    const canvas = this.scene.renderer.domElement;

    canvas.addEventListener("mousemove", (event) => this.onMouseMove(event));
    canvas.addEventListener("click", (event) => this.onClick(event));

  }

  setDragging(isDragging) {
    this.dragging = isDragging;
  }

  resolveNode(object) {
    if (!object) {
      return null;
    }
    if (object.userData?.root) {
      return object.userData.root;
    }
    if (object.userData?.data) {
      return object;
    }
    if (object.parent && object.parent.userData?.data) {
      return object.parent;
    }
    return null;
  }

  onMouseMove(event) {
    const rect = event.target.getBoundingClientRect();
    this.mouse.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
    this.mouse.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;

    this.raycaster.setFromCamera(this.mouse, this.scene.camera);
    const intersects = this.raycaster.intersectObjects(this.nodeManager.nodes, true);

    if (intersects.length > 0) {
      const hit = intersects.find((item) => !item.object.userData?.ignoreRaycast) || intersects[0];
      const target = this.resolveNode(hit.object);
      if (target && this.hovered !== target) {
        this.clearHover();
        this.setHover(target);
      }
    } else {
      this.clearHover();
    }
  }

  onClick() {
    if (this.dragging) {
      return;
    }
    if (this.hovered && this.onSelect) {
      this.onSelect(this.hovered.userData.data);
    }
  }

  setHover(node) {
    this.hovered = node;
    node.scale.setScalar(1.2);
    if (node.userData.ring) {
      node.userData.ring.scale.setScalar(1.2);
      if (!node.userData.fixed) {
        node.userData.ring.material.opacity = 0.6;
      }
    }
  }

  clearHover() {
    if (!this.hovered) {
      return;
    }
    const baseScale = this.hovered.userData?.baseScale || 1;
    this.hovered.scale.setScalar(baseScale);
    if (this.hovered.userData.ring) {
      this.hovered.userData.ring.scale.setScalar(1);
      if (!this.hovered.userData.fixed) {
        this.hovered.userData.ring.material.opacity = 0.3;
      }
    }
    this.hovered = null;
  }
}
