const group=(T,parent,x=0,y=0,z=0)=>{
  const g=new T.Group(); g.position.set(x,y,z); if(parent)parent.add(g); return g;
};
const fieldGLSL=`
uniform float clock, crestHeight, crestRelief, crestLip, crestCurl;
varying vec2 st;
float hash(vec2 p){
  vec3 q=fract(vec3(p.xyx)*vec3(.1031,.1030,.0973));
  q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);
}
float noise2(vec2 p){
  vec2 i=floor(p),f=fract(p); f=f*f*(3.-2.*f);
  return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
}
float fbm(vec2 p){
 float s=0.,a=.51;
 for(int i=0;i<5;i++){s+=a*noise2(p);p=mat2(1.6,-1.25,1.25,1.6)*p+3.3;a*=.505;}
 return s;
}`;
function fieldMesh(T,root,uniforms,cols,rows,deform,paint,alpha=false){
  const g=new T.PlaneGeometry(1,1,cols,rows);
  const m=new T.ShaderMaterial({uniforms,side:T.DoubleSide,transparent:alpha,depthWrite:!alpha,
   vertexShader:fieldGLSL+'\nvoid main(){st=uv;vec3 p;'+deform+'\ngl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.);}',
   fragmentShader:fieldGLSL+'\nvoid main(){'+paint+'\n}'});
  const s=new T.Mesh(g,m);s.frustumCulled=false;s.userData.kreeluxField=!alpha;root.add(s);return s;
}
// Procedural moving water. The crest profile is shared by the face and its aerated lip.
export function wave(kit, options={}){
  const {T}=kit,root=group(T);root.name='BreakingSea';
  const uniforms={clock:{value:0},crestHeight:{value:17.8},crestRelief:{value:1},crestLip:{value:1},crestCurl:{value:1}};
  // Local mesh units before the group's scale. An update is atomic across all surfaces.
  function setProfile(values){
    const keys={height:'crestHeight',relief:'crestRelief',lip:'crestLip',curl:'crestCurl'};
    for(const [key,x] of Object.entries(values)){
      if(!Object.hasOwn(keys,key)||!Number.isFinite(x)||x<0||x>1000)throw Error('Invalid breaker parameter '+key);
    }
    const height=values.height??uniforms.crestHeight.value, relief=values.relief??uniforms.crestRelief.value;
    if(height<=3*relief+.18)throw Error('Crest could invert at this relief');
    for(const [key,x] of Object.entries(values))uniforms[keys[key]].value=x;
  }
  setProfile(options);
  root.userData.setProfile=setProfile;
  const profile=`
  float x=(uv.x-.5)*200.;
  float w=clock*.8;
  float y=crestHeight+crestRelief*(sin(.19*x-w)*1.14+.55*sin(.4*x+.6*w)+2.46*(fbm(vec2(x*.21,clock*.5))-.5));
  float z=1.15*sin(.16*x-.6*w)+.31*sin(x*.58+.75*w);
  float v=uv.y;
  `;
  fieldMesh(T,root,uniforms,620,96,profile+`
   float curl=pow(v,8.);
   p=vec3(x,v*y-.18,z+crestCurl*(-4.6*sin(v*2.68)+4.1*curl)+.86*fbm(vec2(x*.53,v*6.-clock*.7))+.16*sin(19.*v-2.1*clock+sin(.28*x)));
  `,`
   float x=(st.x-.5)*200., v=st.y;
   vec2 flow=vec2(x*.72,v*4.-clock*.64);
   float m=fbm(flow), n=fbm(flow*vec2(4.,1.5)+m*1.32);
   float light=smoothstep(.31,.99,v+.16*m+.029*n);
   vec3 base=mix(vec3(.037,.074,.101),vec3(.019,.124,.118),light);
   vec3 c=mix(base,vec3(.045,.57,.406),pow(light,2.8)*(.46+.52*m));
   c+=vec3(.12,.15,.13)*smoothstep(.89,.99,v+.038*n);
   c+=vec3(.10,.108,.11)*(n-.5)+.15*(m-.5);
   float strand=fbm(vec2(x*2.9+n*1.85,v*3.-clock*1.3));
   float spray=fbm(vec2(x*5.,v*95.-clock*3.)+m*4.);
   float breaking=smoothstep(.825,.99,v+.23*(spray-.45)+.14*(strand-.4));
   float streak=smoothstep(.61,.82,strand+.18*(spray-.42))*smoothstep(.54,.93,v);
   c=mix(c,vec3(.89,.96,.94)*(.84+.27*spray),max(breaking,.85*streak));
   c+=vec3(.16,.17,.19)*pow(max(.0,1.-abs(n-.53)*6.),6.)*(.3+.7*spray)*v;
   c+=.22*smoothstep(.68,.86,strand)*smoothstep(.09,.5,v)*(1.-smoothstep(.45,.89,v));
   c=mix(c,vec3(.76,.84,.88),1.-smoothstep(.06,.21,v-.12*spray));
   gl_FragColor=vec4(c,1.);
  `);
  fieldMesh(T,root,uniforms,650,27,profile+`
    float lumps=fbm(vec2(x*.41,clock*.64));
    p=vec3(x,y-.3+v*crestLip*(1.44+4.66*lumps)+.38*sin(1.9*x+3.*clock)*v,z+2.68-3.58*v+1.25*sin(v*3.1)+(crestCurl-1.)*(4.1-4.6*sin(2.68)));
  `,`
    vec2 p=vec2(st.x*348.,st.y*3.-clock*1.9);
    float grit=fbm(p*6.),turb=fbm(p+grit*.91);
    float a=1.-smoothstep(.53,.895,st.y+.60*(turb-.44)+.24*(grit-.5));
    gl_FragColor=vec4(vec3(.86,.89,.91)+.21*turb+.113*grit,a);
  `,true);
  fieldMesh(T,root,uniforms,680,28,profile+`
    float curl=pow(1.-v*.146,8.);
    float h=fbm(vec2(x*.92,clock+v));
    p=vec3(x,y*(1.-v*.15)+.12+.32*(h-.5),z+crestCurl*(-4.6*sin((1.-v*.15)*2.68)+4.1*curl)+.46+.39*h);
  `,`
    vec2 p=vec2(st.x*320.,st.y*3.-2.*clock);
    float speck=fbm(p*7.), drips=fbm(p+speck*.63);
    float a=1.-smoothstep(.13,.72,st.y+.52*(drips-.45)+.23*(speck-.5));
    gl_FragColor=vec4(.77+.24*speck,.86+.15*speck,.92+.09*speck,a);
  `,true);
  fieldMesh(T,root,uniforms,630,74,profile+`
    float churn=fbm(vec2(x*.72,v*8.-clock*1.31));
    float front=13.+4.*sin(x*.24+clock*.61)+1.67*sin(x*1.72+v*3.1+clock);
    p=vec3(x,.047+(1.-v)*(.42+2.48*churn+.38*sin(x*1.5+v*21.-clock*3.)),z-3.8+v*front);
  `,`
    vec2 p=vec2(st.x*142.,st.y*9.-clock*2.2);
    float n=fbm(p),m=fbm(p*5.3+n*3.),f=fbm(p*12.+m*3.);
    float a=smoothstep(.24,.64,n*.65+m*.47+f*.21);
    vec3 c=mix(vec3(.22,.37,.39),vec3(.91,.94,.95),a);
    c+=.29*(m-.5)+.22*(f-.5);
    c=mix(c,vec3(.98),smoothstep(.82,.95,st.y));
    gl_FragColor=vec4(c,1.);
  `);
  for(const [i,m] of root.children.entries()){m.name='WaveSurface'+i;m.renderOrder=3+i;}
  root.userData.update=t=>{uniforms.clock.value=t;};
  return root;
}
