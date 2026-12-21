// Visible solid silhouettes at the authored camera. Run after evaluating pose, LOD and uniforms.
// Translucent effects, points, lines, sprites and non-depth-writing overlays do not occlude.
// For instancing select the whole mesh. Opaque background onBeforeCompile hooks must leave
// geometry unchanged. For other custom geometry, supply an evaluated mesh or marked field.
export function captureMask(T, renderer, scene, camera, roots, width, height) {
  const selected = new Set(Array.isArray(roots) ? roots : [roots]);
  const validSize = n => Number.isSafeInteger(n) && n > 0 && n <= renderer.capabilities.maxTextureSize;
  if (!renderer?.isWebGLRenderer || !scene?.isScene || !camera?.isCamera || camera.isArrayCamera ||
      !selected.size || !validSize(width) || !validSize(height) || scene.overrideMaterial) {
    throw Error('Expected a WebGL scene, single camera, mesh roots and supported capture size');
  }
  for (const root of selected) {
    let node = root;
    while (node && node !== scene) node = node.parent;
    if (!node) throw Error('Mask root outside scene');
  }
  if (renderer.getContext().isContextLost()) throw Error('WebGL context lost');
  const pass = new T.Scene(), materials = new Set(), cache = [new Map(), new Map()];
  pass.matrixWorldAutoUpdate = false;
  const target = new T.WebGLRenderTarget(width, height);
  const previous = renderer.getRenderTarget(), face = renderer.getActiveCubeFace();
  const mip = renderer.getActiveMipmapLevel(), clear = renderer.getClearColor(new T.Color());
  const alpha = renderer.getClearAlpha(), xr = renderer.xr.enabled;
  const {autoClear, autoClearColor, autoClearDepth} = renderer;

  function materialFor(mesh, src, active) {
    if (!src?.visible || !src.depthWrite || !src.depthTest || !src.colorWrite ||
        src.transmission > 0 || (src.transparent && !src.alphaTest)) return null;
    const field = mesh.userData.kreeluxField === true || src.userData.kreeluxField === true;
    if (mesh.isBatchedMesh || src.displacementMap || src.isRawShaderMaterial ||
        (src.isShaderMaterial && !field) || (active && src.onBeforeCompile !== T.Material.prototype.onBeforeCompile)) {
      throw Error('Unsupported mask geometry or shader on ' + (mesh.name || mesh.uuid));
    }
    const bank = cache[+active];
    if (bank.has(src)) return bank.get(src);
    let mat;
    if (src.isShaderMaterial) {
      // Opt-in only for opaque fields whose solid extent is completely defined by the vertex shader.
      mat = new T.ShaderMaterial({
        side: src.side, uniforms: src.uniforms, defines: {...src.defines}, vertexShader: src.vertexShader,
        fragmentShader: 'void main(){gl_FragColor=vec4(vec3(' + (active ? '1.' : '0.') + '),1.);}'
      });
    } else {
      mat = new T.MeshBasicMaterial({
        side: src.side, toneMapped: false, color: active ? 0xffffff : 0,
        clippingPlanes: src.clippingPlanes, clipIntersection: src.clipIntersection
      });
      if (src.alphaTest > 0) {
        Object.assign(mat, {map: src.map ?? null, alphaMap: src.alphaMap ?? null,
          opacity: src.opacity, vertexColors: src.vertexColors, alphaTest: src.alphaTest});
        // Keep cutout coverage, including black parts of the source texture.
        mat.onBeforeCompile = shader => {
          shader.fragmentShader = shader.fragmentShader.replace('#include <opaque_fragment>', 'gl_FragColor=vec4(diffuse,1.);');
        };
      }
    }
    bank.set(src, mat);
    materials.add(mat);
    return mat;
  }
  try {
    scene.updateMatrixWorld(true);
    camera.updateWorldMatrix(true, false);
    scene.traverseVisible(node => {
      if (!node.isMesh || !node.layers.test(camera.layers)) return;
      let ancestor = node;
      while (ancestor && !selected.has(ancestor)) ancestor = ancestor.parent;
      const mask = src => materialFor(node, src, !!ancestor);
      const mat = Array.isArray(node.material) ? node.material.map(mask) : mask(node.material);
      if (Array.isArray(mat) ? !mat.some(Boolean) : !mat) return;
      // Flat proxies avoid replacing authored materials, parenting, or calling reflection callbacks.
      let proxy;
      if (node.isInstancedMesh) {
        proxy = new T.InstancedMesh(node.geometry, mat, 0);
        proxy.count = node.count;
        proxy.instanceMatrix = node.instanceMatrix;
        proxy.morphTexture = node.morphTexture;
      } else if (node.isSkinnedMesh) {
        proxy = new T.SkinnedMesh(node.geometry, mat);
        proxy.skeleton = node.skeleton;
        proxy.bindMatrix.copy(node.bindMatrix);
        proxy.bindMatrixInverse.copy(node.bindMatrixInverse);
      } else {
        proxy = new T.Mesh(node.geometry, mat);
      }
      proxy.morphTargetInfluences = node.morphTargetInfluences;
      proxy.matrixWorld.copy(node.matrixWorld);
      proxy.layers.mask = node.layers.mask;
      proxy.frustumCulled = false;
      pass.add(proxy);
    });
    renderer.xr.enabled = false;
    renderer.autoClear = renderer.autoClearColor = renderer.autoClearDepth = true;
    renderer.setRenderTarget(target);
    renderer.setClearColor(0, 1);
    renderer.render(pass, camera);
    const pixels = new Uint8Array(width * height * 4), result = new Uint8Array(width * height);
    renderer.readRenderTargetPixels(target, 0, 0, width, height, pixels);
    if (renderer.getContext().isContextLost()) throw Error('WebGL context lost');
    for (let y = 0; y < height; y++) {
      let src = (height - 1 - y) * width * 4;
      for (let x = 0; x < width; x++, src += 4) result[y * width + x] = +(pixels[src] >= 128);
    }
    return result;
  } finally {
    Object.assign(renderer, {autoClear, autoClearColor, autoClearDepth});
    renderer.xr.enabled = xr;
    renderer.setRenderTarget(previous, face, mip);
    renderer.setClearColor(clear, alpha);
    target.dispose();
    for (const mat of materials) mat.dispose();
  }
}
