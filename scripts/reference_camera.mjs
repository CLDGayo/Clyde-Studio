// Three.js local-axis pose and lens refinement. Call after evaluating the absolute authored pose.
export function fitCamera(T, camera, offsets, localFrame) {
  if (!offsets) return;
  const row = offsets[localFrame];
  if (!row || row.length !== 6 || !row.every(Number.isFinite)) throw Error('Invalid camera sample');
  const [x, y, z, logFocal, side, lift] = row;
  const axis = new T.Vector3(x, y, z), angle = axis.length();
  camera.translateX(side);
  camera.translateY(lift);
  if (angle > 1e-10) camera.rotateOnAxis(axis.normalize(), angle);
  const fov = 2 * Math.atan(Math.tan(camera.fov * Math.PI / 360) / Math.exp(logFocal)) * 180 / Math.PI;
  if (!(fov > 1 && fov < 165)) throw Error('Unsafe field of view');
  camera.fov = fov;
  camera.updateProjectionMatrix();
  camera.updateMatrixWorld(true);
}

// Display-referred grade of the current Three.js framebuffer. There is no reference texture.
export function displayGrade(T, renderer) {
  const size = renderer.getDrawingBufferSize(new T.Vector2());
  const buffer = new T.FramebufferTexture(size.x, size.y);
  const uniforms = {
    picture: {value: buffer}, center: {value: new T.Vector3()},
    lift: {value: new T.Vector3()}, slope: {value: 1},
  };
  const material = new T.ShaderMaterial({
    uniforms, depthWrite: false, depthTest: false,
    vertexShader: 'varying vec2 st; void main(){st=uv;gl_Position=vec4(position.xy,0.0,1.0);}',
    fragmentShader: `varying vec2 st;
       uniform sampler2D picture;
       uniform vec3 center,lift;
       uniform float slope;
       void main(){
         vec3 src=texture2D(picture,st).rgb;
         float l=dot(src,vec3(.2126,.7152,.0722));
         vec3 delta=(src-center)*(slope-1.)+lift;
         vec3 room=mix(src,1.-src,step(vec3(0.),delta));
         vec3 grade=src+delta*smoothstep(vec3(.0),vec3(.19),room);
         gl_FragColor=vec4(clamp(grade,0.,1.),1.);
       }`
  });
  const quad = new T.Mesh(new T.PlaneGeometry(2,2), material);
  quad.frustumCulled = false;
  const pass = new T.Scene(), cam = new T.Camera();
  pass.add(quad);
  function apply(keys, frame) {
    if (!keys?.length) return;
    let i=0;
    while (i+1 < keys.length && keys[i+1][0] <= frame) ++i;
    const a=keys[i], b=keys[i+1] || a;
    const fraction=a===b ? 0 : T.MathUtils.smoothstep(frame,a[0],b[0]);
    const state=a.map((val,j)=>val+(b[j]-val)*fraction);
    if (state.length!==8 || !state.every(Number.isFinite)) throw Error('Invalid grading samples');
    uniforms.center.value.fromArray(state,1);
    uniforms.lift.value.fromArray(state,4);
    uniforms.slope.value=state[7];
    renderer.copyFramebufferToTexture(buffer);
    renderer.render(pass,cam);
  }
  function dispose() { quad.geometry.dispose(); material.dispose(); buffer.dispose(); }
  return {apply,dispose};
}
