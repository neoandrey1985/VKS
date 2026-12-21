/* 3D-аватар для камеры ВКС.
   Готовые персонажи — своя геометрия. «Свой» — файл VRM 0.x / 1.0 (VRoid Studio).
   three (MIT) и @pixiv/three-vrm (MIT) собираются в stage.js:
   cd /tmp/avatar-build && npx esbuild /agent/repos/VKS/frontend/vendor/avatar/stage.mjs --bundle --format=esm --outfile=/agent/repos/VKS/frontend/vendor/avatar/stage.js --minify
*/
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { VRMLoaderPlugin, VRMUtils } from '@pixiv/three-vrm';

const PRESETS = {
  mira: { skin: '#f3c7a6', hair: '#3a2a24', top: '#f4f0e8', iris: '#4a3428', style: 'long' },
  ken: { skin: '#e7b892', hair: '#1c1c1c', top: '#3d6ea8', iris: '#2c3a28', style: 'short' },
  lina: { skin: '#f6d3be', hair: '#e2bc90', top: '#6e9a72', iris: '#6a4a2a', style: 'bun' },
  ren: { skin: '#f0c29a', hair: '#151922', top: '#2c3340', iris: '#243044', style: 'side' }
};

function mat(color, rough) {
  return new THREE.MeshStandardMaterial({ color, roughness: rough == null ? 0.55 : rough, metalness: 0.02 });
}

function add(parent, geo, material, x, y, z, sx, sy, sz) {
  const mesh = new THREE.Mesh(geo, material);
  mesh.position.set(x, y, z);
  if (sx) mesh.scale.set(sx, sy || sx, sz || sx);
  mesh.castShadow = false;
  parent.add(mesh);
  return mesh;
}

function buildHair(style, color) {
  const g = new THREE.Group();
  const m = mat(color, 0.62);
  const cap = (theta, y, z, r) => add(g, new THREE.SphereGeometry(r || 0.48, 28, 18, 0, Math.PI * 2, 0, theta), m, 0, y, z);
  if (style === 'short') {
    cap(Math.PI * 0.46, 0.28, -0.06);
    add(g, new THREE.SphereGeometry(0.14, 16, 12), m, -0.32, 0.16, 0.02, 1, 0.65, 0.7);
    add(g, new THREE.SphereGeometry(0.14, 16, 12), m, 0.32, 0.16, 0.02, 1, 0.65, 0.7);
    return g;
  }
  if (style === 'bun') {
    cap(Math.PI * 0.44, 0.3, -0.06);
    add(g, new THREE.SphereGeometry(0.18, 18, 14), m, 0, 0.58, -0.1);
    add(g, new THREE.CapsuleGeometry(0.06, 0.22, 4, 8), m, -0.38, 0.02, -0.02);
    add(g, new THREE.CapsuleGeometry(0.06, 0.22, 4, 8), m, 0.38, 0.02, -0.02);
    return g;
  }
  if (style === 'side') {
    cap(Math.PI * 0.46, 0.28, -0.08, 0.47);
    add(g, new THREE.BoxGeometry(0.34, 0.06, 0.1), m, 0.06, 0.32, 0.32);
    add(g, new THREE.CapsuleGeometry(0.08, 0.36, 4, 8), m, 0.38, -0.02, 0.02);
    return g;
  }
  cap(Math.PI * 0.46, 0.3, -0.08);
  add(g, new THREE.BoxGeometry(0.46, 0.06, 0.08), m, 0, 0.32, 0.32);
  add(g, new THREE.CapsuleGeometry(0.09, 0.62, 4, 8), m, -0.34, -0.22, -0.02);
  add(g, new THREE.CapsuleGeometry(0.09, 0.62, 4, 8), m, 0.34, -0.22, -0.02);
  add(g, new THREE.SphereGeometry(0.28, 16, 12), m, 0, 0.02, -0.32);
  return g;
}

function buildPreset(id) {
  const spec = PRESETS[id] || PRESETS.mira;
  const root = new THREE.Group();
  root.name = id;
  const skin = mat(spec.skin, 0.48);
  const head = new THREE.Group();
  head.name = 'head';
  add(head, new THREE.SphereGeometry(0.46, 32, 24), skin, 0, 0.12, 0, 1, 1.06, 0.96);
  head.add(buildHair(spec.style, spec.hair));
  const eyeL = new THREE.Group();
  const eyeR = new THREE.Group();
  eyeL.position.set(-0.15, 0.1, 0.4);
  eyeR.position.set(0.15, 0.1, 0.4);
  const white = mat('#f7f7f5', 0.25);
  const iris = mat(spec.iris, 0.3);
  const pupil = mat('#1a1a1a', 0.2);
  [eyeL, eyeR].forEach((eye) => {
    add(eye, new THREE.SphereGeometry(0.09, 16, 12), white, 0, 0, 0, 1, 0.82, 0.55);
    add(eye, new THREE.SphereGeometry(0.045, 14, 10), iris, 0, 0, 0.05);
    add(eye, new THREE.SphereGeometry(0.022, 10, 8), pupil, 0, 0, 0.08);
    head.add(eye);
  });
  add(head, new THREE.SphereGeometry(0.045, 12, 10), skin, 0, -0.02, 0.42, 1, 0.7, 0.8);
  const mouth = add(head, new THREE.SphereGeometry(0.07, 14, 10), mat('#c45b6a', 0.4), 0, -0.16, 0.4, 1.3, 0.35, 0.45);
  mouth.name = 'mouth';
  [-0.15, 0.15].forEach((x) => {
    const brow = add(head, new THREE.CapsuleGeometry(0.011, 0.1, 3, 6), mat(spec.hair, 0.5), x, 0.22, 0.4);
    brow.rotation.z = Math.PI / 2;
  });
  add(head, new THREE.SphereGeometry(0.045, 10, 8), mat('#e7a0a8', 0.5), -0.24, -0.02, 0.32, 1, 0.6, 0.4);
  add(head, new THREE.SphereGeometry(0.045, 10, 8), mat('#e7a0a8', 0.5), 0.24, -0.02, 0.32, 1, 0.6, 0.4);
  root.add(head);
  add(root, new THREE.CapsuleGeometry(0.12, 0.08, 4, 8), skin, 0, -0.28, 0);
  add(root, new THREE.CapsuleGeometry(0.42, 0.28, 6, 12), mat(spec.top, 0.6), 0, -0.78, 0, 1, 1, 0.72);
  root.userData.parts = { head, eyeL, eyeR, mouth, restMouth: mouth.scale.clone(), restMouthY: mouth.position.y };
  return root;
}

function smooth(stage, face, now) {
  if (!stage.sm) stage.sm = { yaw: 0, pitch: 0, roll: 0, blink: 0, jaw: 0, smile: 0, funnel: 0 };
  let target = face;
  if (!target) {
    if (!stage.nextBlink || now > stage.nextBlink) {
      stage.blinkUntil = now + 0.12;
      stage.nextBlink = now + 2.4 + Math.random() * 2.2;
    }
    target = { yaw: 0, pitch: 0, roll: 0, blink: now < (stage.blinkUntil || 0) ? 1 : 0, jaw: 0.02, smile: 0.08, funnel: 0 };
  }
  const k = 0.38;
  Object.keys(stage.sm).forEach((key) => {
    const v = +target[key] || 0;
    stage.sm[key] += (v - stage.sm[key]) * k;
  });
  return stage.sm;
}

function applyPreset(root, pose, now) {
  const parts = root.userData.parts;
  const breathe = Math.sin(now * 1.6) * 0.012;
  root.position.y = breathe;
  parts.head.rotation.set(pose.pitch, pose.yaw, pose.roll);
  const shut = 1 - Math.min(1, Math.max(0, pose.blink));
  parts.eyeL.scale.y = 0.15 + shut * 0.85;
  parts.eyeR.scale.y = 0.15 + shut * 0.85;
  const mouth = parts.mouth;
  const open = Math.min(1, Math.max(0, pose.jaw));
  const smile = Math.min(1, Math.max(0, pose.smile));
  const funnel = Math.min(1, Math.max(0, pose.funnel));
  mouth.scale.set(
    parts.restMouth.x * (1.05 + smile * 0.45 - funnel * 0.2),
    parts.restMouth.y * (1 + open * 3.2 + funnel * 1.4),
    parts.restMouth.z
  );
  mouth.position.y = parts.restMouthY - open * 0.03;
}

function applyVrm(vrm, pose, dt) {
  const em = vrm.expressionManager;
  if (em) {
    const set = (name, value) => { try { em.setValue(name, Math.max(0, Math.min(1, value))); } catch (e) {} };
    set('blink', pose.blink);
    set('blinkLeft', pose.blink);
    set('blinkRight', pose.blink);
    set('aa', pose.jaw);
    set('oh', pose.funnel);
    set('ee', pose.smile * 0.65);
    set('happy', pose.smile * 0.85);
    em.update();
  }
  if (typeof vrm.update === 'function') vrm.update(dt);
  const human = vrm.humanoid;
  const head = human && human.getNormalizedBoneNode('head');
  if (head) {
    if (!head.userData.rest) head.userData.rest = head.quaternion.clone();
    const euler = new THREE.Euler(pose.pitch * 0.9, pose.yaw * 0.9, pose.roll * 0.8, 'YXZ');
    const delta = new THREE.Quaternion().setFromEuler(euler);
    head.quaternion.copy(head.userData.rest).multiply(delta);
  }
}

export function createStage() {
  const canvas = document.createElement('canvas');
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, preserveDrawingBuffer: true });
  renderer.setClearColor(0x000000, 0);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(28, 16 / 9, 0.05, 30);
  scene.add(new THREE.AmbientLight(0xffffff, 0.72));
  const hemi = new THREE.HemisphereLight(0xdfe8f6, 0x6a5346, 0.45);
  scene.add(hemi);
  const key = new THREE.DirectionalLight(0xffffff, 1.15);
  key.position.set(0.6, 1.4, 1.6);
  scene.add(key);
  const fill = new THREE.DirectionalLight(0xc5d4ea, 0.35);
  fill.position.set(-1.2, 0.4, 0.6);
  scene.add(fill);
  const stage = { scene, camera, renderer, canvas, preset: null, vrm: null, mode: 'preset', last: 0 };
  return {
    canvas,
    async setPreset(id) {
      this.clear();
      stage.preset = buildPreset(id);
      scene.add(stage.preset);
      stage.mode = 'preset';
      camera.position.set(0, 0.16, 2.55);
      camera.lookAt(0, 0.02, 0);
    },
    async setVrm(buffer) {
      this.clear();
      const loader = new GLTFLoader();
      loader.register((parser) => new VRMLoaderPlugin(parser));
      const gltf = await loader.parseAsync(buffer, '');
      const vrm = gltf.userData.vrm;
      if (!vrm) throw new Error('not vrm');
      const ver = String((vrm.meta && (vrm.meta.metaVersion || vrm.meta.specVersion)) || '');
      if (ver === '0' || ver.indexOf('0.') === 0) {
        try { VRMUtils.rotateVRM0(vrm); } catch (e) {}
      }
      scene.add(vrm.scene);
      stage.vrm = vrm;
      stage.mode = 'vrm';
    },
    clear() {
      if (stage.vrm) {
        scene.remove(stage.vrm.scene);
        try { VRMUtils.deepDispose(stage.vrm.scene); } catch (e) {}
        stage.vrm = null;
      }
      if (stage.preset) {
        scene.remove(stage.preset);
        stage.preset.traverse((obj) => {
          if (obj.geometry) obj.geometry.dispose();
          if (obj.material) {
            const list = Array.isArray(obj.material) ? obj.material : [obj.material];
            list.forEach((m) => { try { m.dispose(); } catch (e) {} });
          }
        });
        stage.preset = null;
      }
    },
    render(width, height, face) {
      const w = Math.max(2, width | 0);
      const h = Math.max(2, height | 0);
      if (canvas.width !== w || canvas.height !== h) {
        renderer.setSize(w, h, false);
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
      }
      const now = performance.now() / 1000;
      const dt = stage.last ? Math.min(0.05, now - stage.last) : 0.016;
      stage.last = now;
      const pose = smooth(stage, face, now);
      if (stage.mode === 'vrm' && stage.vrm) {
        applyVrm(stage.vrm, pose, dt);
        const head = stage.vrm.humanoid && stage.vrm.humanoid.getNormalizedBoneNode('head');
        if (head) {
          const p = new THREE.Vector3();
          head.getWorldPosition(p);
          camera.position.set(p.x, p.y, p.z + 0.72);
          camera.lookAt(p.x, p.y - 0.02, p.z);
        }
      } else if (stage.preset) {
        applyPreset(stage.preset, pose, now);
        camera.position.set(0, 0.16, 2.55);
        camera.lookAt(0, 0.02, 0);
      }
      renderer.render(scene, camera);
      return canvas;
    },
    dispose() {
      this.clear();
      renderer.dispose();
    }
  };
}
