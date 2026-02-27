import { THREE } from "./scene.js";
import { DragControls } from "../vendor/three/examples/jsm/controls/DragControls.js";

export class DragController {
  constructor(scene, nodeManager, options = {}) {
    this.scene = scene;
    this.nodeManager = nodeManager;
    this.domElement = scene.renderer.domElement;
    this.raycaster = new THREE.Raycaster();
    this.mouse = new THREE.Vector2();
    this.autoRotateState = scene.controls.autoRotate;
    this.dragControls = null;
    this.onDragStateChange = options.onDragStateChange || null;

    this.init();
  }

  init() {
    this.createDragControls();
    this.domElement.addEventListener("dblclick", (event) => this.onDoubleClick(event));
  }

  createDragControls() {
    if (this.dragControls) {
      this.dragControls.dispose();
    }
    this.dragControls = new DragControls(this.nodeManager.nodes, this.scene.camera, this.domElement);
    this.dragControls.transformGroup = true;

    this.dragControls.addEventListener("dragstart", (event) => this.onDragStart(event));
    this.dragControls.addEventListener("drag", (event) => this.onDrag(event));
    this.dragControls.addEventListener("dragend", (event) => this.onDragEnd(event));
  }

  setNodes(nodes) {
    if (!this.dragControls) {
      return;
    }
    this.dragControls.objects = nodes;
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

  applyHighlight(node, enabled) {
    const scale = enabled ? 1.3 : node.userData?.baseScale || 1;
    node.scale.setScalar(scale);
    node.traverse((child) => {
      if (child.isMesh && child.material && child.userData?.root) {
        child.material.emissiveIntensity = enabled ? 0.9 : 0.5;
      }
    });
  }

  applyFixedStyle(node, fixed) {
    const ring = node.userData?.ring;
    const baseColor = node.userData?.baseColor;
    if (ring && baseColor) {
      ring.material.color.copy(fixed ? new THREE.Color(0xffcc55) : baseColor);
      ring.material.opacity = fixed ? 0.75 : 0.3;
    }
    if (fixed) {
      if (!node.userData.fixedMarker) {
        const markerGeo = new THREE.OctahedronGeometry(0.28, 0);
        const markerMat = new THREE.MeshBasicMaterial({ color: 0xffcc55 });
        const marker = new THREE.Mesh(markerGeo, markerMat);
        marker.position.set(0, 1.4, 0);
        node.add(marker);
        node.userData.fixedMarker = marker;
      }
    } else if (node.userData.fixedMarker) {
      node.remove(node.userData.fixedMarker);
      node.userData.fixedMarker = null;
    }
  }

  onDragStart(event) {
    const node = this.resolveNode(event.object);
    if (!node) {
      return;
    }
    node.userData.dragging = true;
    this.autoRotateState = this.scene.controls.autoRotate;
    this.scene.controls.enabled = false;
    this.scene.controls.autoRotate = false;
    if (this.onDragStateChange) {
      this.onDragStateChange(true);
    }
    this.applyHighlight(node, true);
  }

  onDrag(event) {
    const node = this.resolveNode(event.object);
    if (!node) {
      return;
    }
    this.nodeManager.updateConnectionsForNode(node);
  }

  onDragEnd(event) {
    const node = this.resolveNode(event.object);
    if (!node) {
      return;
    }
    node.userData.dragging = false;
    this.scene.controls.enabled = true;
    this.scene.controls.autoRotate = this.autoRotateState;
    if (this.onDragStateChange) {
      this.onDragStateChange(false);
    }
    this.applyHighlight(node, false);
    if (node.userData.fixed) {
      this.applyFixedStyle(node, true);
    }
  }

  onDoubleClick(event) {
    const rect = this.domElement.getBoundingClientRect();
    this.mouse.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
    this.mouse.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
    this.raycaster.setFromCamera(this.mouse, this.scene.camera);

    const intersects = this.raycaster.intersectObjects(this.nodeManager.nodes, true);
    if (!intersects.length) {
      return;
    }

    const hit = intersects.find((item) => !item.object.userData?.ignoreRaycast) || intersects[0];
    const node = this.resolveNode(hit.object);
    if (!node) {
      return;
    }
    node.userData.fixed = !node.userData.fixed;
    this.applyFixedStyle(node, node.userData.fixed);
  }
}
