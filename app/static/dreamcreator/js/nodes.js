import { THREE } from "./scene.js";

const COLOR_MAP = {
  blue: 0x00aaff,
  green: 0x00ff88,
  purple: 0xaa00ff,
  orange: 0xff8800,
};

const LOD_LEVELS = [
  { segments: 32, distance: 0 },
  { segments: 24, distance: 12 },
  { segments: 16, distance: 22 },
  { segments: 8, distance: 35 },
];

function ensurePosition(data, index, total) {
  const pos = data.position;
  const hasPos =
    pos &&
    Number.isFinite(pos.x) &&
    Number.isFinite(pos.y) &&
    Number.isFinite(pos.z);
  const isZero = hasPos && pos.x === 0 && pos.y === 0 && pos.z === 0;
  if (hasPos && !(isZero && total > 1)) {
    return;
  }
  const count = Math.max(total, 1);
  const offset = 2 / count;
  const increment = Math.PI * (3 - Math.sqrt(5));
  const y = (index * offset - 1) + offset / 2;
  const r = Math.sqrt(Math.max(0, 1 - y * y));
  const phi = index * increment;
  const radius = 18 + (index % 6);
  data.position = {
    x: Math.cos(phi) * r * radius,
    y: y * radius,
    z: Math.sin(phi) * r * radius,
  };
}

export class NodeManager {
  constructor(scene, camera, labelLayer) {
    this.scene = scene;
    this.camera = camera;
    this.labelLayer = labelLayer;
    this.nodes = [];
    this.nodeMap = new Map();
    this.connections = [];
    this.labels = new Map();
  }

  createNodes(nodeData) {
    const total = nodeData.length;
    nodeData.forEach((data, index) => {
      ensurePosition(data, index, total);
      const node = this.createNode(data);
      this.nodes.push(node);
      this.nodeMap.set(data.id, node);
      this.scene.add(node);
    });
  }

  createNode(data) {
    const score = Number.isFinite(data.score) ? data.score : 0;
    const size = 0.6 + (score / 100) * 0.9;
    const color = COLOR_MAP[data.type] || 0xffffff;
    const baseColor = new THREE.Color(color);
    const lod = new THREE.LOD();
    lod.autoUpdate = true;
    LOD_LEVELS.forEach((level) => {
      const geometry = new THREE.SphereGeometry(size, level.segments, level.segments);
      const material = new THREE.MeshPhongMaterial({
        color,
        emissive: color,
        emissiveIntensity: 0.5,
        shininess: 100,
        transparent: true,
        opacity: 0.95,
      });
      const mesh = new THREE.Mesh(geometry, material);
      mesh.userData.root = lod;
      lod.addLevel(mesh, level.distance);
    });

    lod.position.set(data.position.x, data.position.y, data.position.z);
    lod.userData = { data, baseScale: 1, baseColor };

    const ringGeo = new THREE.RingGeometry(size + 0.2, size + 0.4, 32);
    const ringMat = new THREE.MeshBasicMaterial({
      color,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.3,
    });
    const ring = new THREE.Mesh(ringGeo, ringMat);
    ring.lookAt(this.camera.position);
    ring.userData.ignoreRaycast = true;
    lod.add(ring);
    lod.userData.ring = ring;

    const label = document.createElement("div");
    label.className = "label";
    label.textContent = data.label;
    label.style.opacity = "0";
    this.labelLayer.appendChild(label);
    this.labels.set(lod.uuid, label);

    return lod;
  }

  createConnections(edgeData) {
    edgeData.forEach((edge) => {
      const fromNode = this.nodeMap.get(edge.from);
      const toNode = this.nodeMap.get(edge.to);
      if (!fromNode || !toNode) {
        return;
      }
      const connection = this.createConnection(fromNode, toNode, edge.strength);
      this.connections.push(connection);
      this.scene.add(connection.line);
      this.scene.add(connection.particle);
    });
  }

  createConnection(fromNode, toNode, strength = 0.5) {
    const startPos = fromNode.position.clone();
    const endPos = toNode.position.clone();
    const offset = new THREE.Vector3(
      (Math.random() - 0.5) * 6,
      (Math.random() - 0.5) * 6,
      (Math.random() - 0.5) * 6
    );
    const midVec = startPos.clone().add(endPos).multiplyScalar(0.5).add(offset);

    const curve = new THREE.CatmullRomCurve3([startPos.clone(), midVec, endPos.clone()]);
    const points = curve.getPoints(50);
    const geometry = new THREE.BufferGeometry().setFromPoints(points);
    const color = (fromNode.userData?.baseColor || new THREE.Color(0xffffff)).clone();
    const material = new THREE.LineBasicMaterial({
      color,
      transparent: true,
      opacity: 0.3 + strength * 0.3,
    });
    const line = new THREE.Line(geometry, material);

    const particleGeo = new THREE.BufferGeometry();
    particleGeo.setAttribute("position", new THREE.Float32BufferAttribute([0, 0, 0], 3));
    const particleMat = new THREE.PointsMaterial({
      color: 0xffffff,
      size: 0.6,
      transparent: true,
      opacity: 0.8,
    });
    const particle = new THREE.Points(particleGeo, particleMat);

    return {
      line,
      curve,
      particle,
      progress: Math.random(),
      speed: 0.002 + Math.random() * 0.004,
      fromId: fromNode.userData.data.id,
      toId: toNode.userData.data.id,
      fromNode,
      toNode,
      offset,
    };
  }

  animateConnections() {
    this.connections.forEach((conn) => {
      conn.progress += conn.speed;
      if (conn.progress > 1) {
        conn.progress = 0;
      }
      const point = conn.curve.getPoint(conn.progress);
      conn.particle.position.copy(point);
    });
  }

  updateLabels() {
    const width = window.innerWidth;
    const height = window.innerHeight;
    this.nodes.forEach((node) => {
      const label = this.labels.get(node.uuid);
      if (!label) {
        return;
      }
      if (!node.visible) {
        label.style.opacity = "0";
        return;
      }
      const vector = node.position.clone().project(this.camera);
      const distance = this.camera.position.distanceTo(node.position);
      if (vector.z > 1 || distance > 16) {
        label.style.opacity = "0";
        return;
      }
      const x = (vector.x * 0.5 + 0.5) * width;
      const y = (-vector.y * 0.5 + 0.5) * height;
      label.style.transform = `translate(-50%, -50%) translate(${x}px, ${y}px)`;
      label.style.opacity = "1";
    });
  }

  updateBillboards() {
    this.nodes.forEach((node) => {
      if (node.userData.ring) {
        node.userData.ring.lookAt(this.camera.position);
      }
    });
  }

  refreshConnection(conn) {
    const start = conn.fromNode.position.clone();
    const end = conn.toNode.position.clone();
    const mid = start.clone().add(end).multiplyScalar(0.5).add(conn.offset);
    conn.curve = new THREE.CatmullRomCurve3([start.clone(), mid, end.clone()]);
    const points = conn.curve.getPoints(50);
    conn.line.geometry.setFromPoints(points);
  }

  updateConnectionsForNode(node) {
    this.connections.forEach((conn) => {
      if (conn.fromNode !== node && conn.toNode !== node) {
        return;
      }
      this.refreshConnection(conn);
    });
  }

  updateConnections() {
    this.connections.forEach((conn) => this.refreshConnection(conn));
  }

  clear() {
    this.nodes.forEach((node) => {
      this.scene.remove(node);
    });
    this.connections.forEach((conn) => {
      this.scene.remove(conn.line);
      this.scene.remove(conn.particle);
    });
    this.labels.forEach((label) => label.remove());
    this.nodes.length = 0;
    this.connections.length = 0;
    this.labels.clear();
    this.nodeMap.clear();
  }

  addNode(data) {
    const node = this.createNode(data);
    node.scale.set(0.01, 0.01, 0.01);
    this.nodes.push(node);
    this.nodeMap.set(data.id, node);
    this.scene.add(node);

    let scale = 0.01;
    const animate = () => {
      scale += 0.05;
      node.scale.setScalar(Math.min(scale, 1));
      if (scale < 1) {
        requestAnimationFrame(animate);
      }
    };
    animate();
  }

  setFilter(filter) {
    const showAll = filter === "all";
    this.nodes.forEach((node) => {
      const type = node.userData.data.type;
      node.visible = showAll || type === filter;
    });
    this.connections.forEach((conn) => {
      conn.line.visible = conn.fromNode.visible && conn.toNode.visible;
      conn.particle.visible = conn.line.visible;
    });
  }
}
