import * as THREE from "../vendor/three/three.module.js";
import { OrbitControls } from "../vendor/three/examples/jsm/controls/OrbitControls.js";

export class DreamCreatorScene {
  constructor(container) {
    this.container = container;
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(60, window.innerWidth / window.innerHeight, 0.1, 1000);
    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    this.clock = new THREE.Clock();
    this.onFrame = null;

    this.init();
  }

  init() {
    this.renderer.setSize(window.innerWidth, window.innerHeight);
    this.renderer.setPixelRatio(window.devicePixelRatio || 1);
    this.container.appendChild(this.renderer.domElement);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.05;
    this.controls.autoRotate = true;
    this.controls.autoRotateSpeed = 0.5;
    this.controls.minDistance = 10;
    this.controls.maxDistance = 120;

    this.camera.position.set(0, 20, 40);
    this.camera.lookAt(0, 0, 0);

    this.setupLights();
    this.createCoreHub();
    this.createStarfield();

    window.addEventListener("resize", () => this.handleResize());

    this.animate();
  }

  setupLights() {
    const ambientLight = new THREE.AmbientLight(0x404040, 2);
    this.scene.add(ambientLight);

    const pointLight = new THREE.PointLight(0xffffff, 2, 100);
    pointLight.position.set(10, 10, 10);
    this.scene.add(pointLight);

    const pointLight2 = new THREE.PointLight(0x00ffff, 1.5, 100);
    pointLight2.position.set(-10, -10, -10);
    this.scene.add(pointLight2);
  }

  createCoreHub() {
    const coreGeometry = new THREE.IcosahedronGeometry(5, 2);
    const coreMaterial = new THREE.MeshBasicMaterial({
      color: 0xffffff,
      wireframe: true,
      transparent: true,
      opacity: 0.3,
    });
    this.coreSphere = new THREE.Mesh(coreGeometry, coreMaterial);
    this.scene.add(this.coreSphere);

    const innerCoreGeo = new THREE.SphereGeometry(2.5, 32, 32);
    const innerCoreMat = new THREE.MeshPhongMaterial({
      color: 0xaa00ff,
      emissive: 0x4400aa,
      emissiveIntensity: 0.8,
      shininess: 100,
    });
    this.innerCore = new THREE.Mesh(innerCoreGeo, innerCoreMat);
    this.scene.add(this.innerCore);
  }

  createStarfield() {
    const starGeometry = new THREE.BufferGeometry();
    const starCount = 1000;
    const positions = new Float32Array(starCount * 3);

    for (let i = 0; i < starCount * 3; i += 3) {
      positions[i] = (Math.random() - 0.5) * 200;
      positions[i + 1] = (Math.random() - 0.5) * 200;
      positions[i + 2] = (Math.random() - 0.5) * 200;
    }

    starGeometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));

    const starMaterial = new THREE.PointsMaterial({
      color: 0xffffff,
      size: 0.5,
      transparent: true,
      opacity: 0.7,
    });

    this.stars = new THREE.Points(starGeometry, starMaterial);
    this.scene.add(this.stars);
  }

  handleResize() {
    const width = window.innerWidth;
    const height = window.innerHeight;
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(width, height);
  }

  setAnimationHook(callback) {
    this.onFrame = callback;
  }

  animate() {
    requestAnimationFrame(() => this.animate());

    const delta = this.clock.getDelta();

    this.coreSphere.rotation.y += 0.002;
    this.coreSphere.rotation.z += 0.001;
    this.innerCore.rotation.y -= 0.005;
    this.stars.rotation.y += 0.0001;

    if (this.onFrame) {
      this.onFrame(delta);
    }

    this.controls.update();
    this.renderer.render(this.scene, this.camera);
  }
}

export { THREE };
