// Reusable cliff street. Facades face the +X side of the promenade.
import {sceneryBatch,randomStream,mesh,patch,field} from './landscape.mjs';
export function harbor(T,parent,{seed=57,origin=[-15,0,9],count=9,spacing=6.8,elevation=4.6}={}){
  const root=new T.Group();root.name='Harbor';root.position.fromArray(origin);parent.add(root);
  const b=sceneryBatch(T,root,'Seafront'),r=randomStream(seed),noise=field(seed);
  const cube=new T.BoxGeometry(),pole=new T.CylinderGeometry(.5,.5,1,12);
  const ball=new T.IcosahedronGeometry(.5,1);
  const box=(...args)=>b.place(cube,...args);
  const h=elevation, L=count*spacing;
  const stone=patch(T,240,48,(u,v)=>{
    const z=-u*L+2,x=.28*noise(u*91,v*2)+.21*Math.sin(v*27+noise(u*20,v*7))+.42*noise(u*25,v*15)+1.5*(1-v);
    const tint=.76+.13*Math.sin(v*71)+.29*noise(u*64,v*26);
    return [x,-5+(h+5)*v,z,new T.Color(0xf0cb9b).multiplyScalar(tint)];
  });
  const cliff=mesh(T,root,'Strata',stone,new T.MeshStandardMaterial({vertexColors:true,side:T.DoubleSide}));
  cliff.material.name='Stone';
  box(0xcc9e76,-13,h/2-3,-L/2+2,26,h+6,L);
  box(0xf0d4b0,-2,h,-L/2+2,6,.23,L);
  const ivory=0xfff4d7,glass=0x254858,metal=0x203649;
  for(let z=1.8;z>2-L;z-=1.45){
    box(ivory,.82,h+.6,z,.095,1.12,.095);
    for(const y of [.37,.75,1.13])box(ivory,.82,h+y,z-.725,.085,.07,1.48);
    if(Math.round((1.8-z)/1.45)%5===0){
      b.place(pole,metal,.48,h+1.67,z,.115,3.2,.115);
      box(metal,.48,h+3.21,z,.46,.1,.46);
      box(0xffdfa3,.48,h+3.45,z,.32,.44,.32);
      box(metal,.48,h+3.7,z,.52,.12,.52);
    }
  }
  for(let i=0;i<count;i++){
    const z=-i*spacing-1.5,roof=h+5.95+1.25*r(),w=spacing-.45;
    box([0xf69976,0xefcb85,0x83baba,0xffecd3,0xe58864][i%5],-7.2,(h+roof)/2,z,6,roof-h,w);
    for(const s of [-1,1]){
      box(0x953a2c,-7.2+s*1.63,roof+.65,z,3.77,.22,w+.5,0,0,-s*.41);
      for(let a=0;a<18;a++)box(0xbb5534,-7.2+s*1.63,roof+.765,z-w/2+w*a/17,3.78,.06,.082,0,0,-s*.41);
    }
    box(ivory,-7.2,roof+.04,z,6.49,.21,w+.48);
    box(0xebcc9f,-8.6,roof+1.3,z-1,.68,2.61,.66);
    for(const k of [-1,0,1])for(const j of [1.42,4.25]){
      const y=h+j,zz=z+k*w*.3;
      box(ivory,-4.14,y,zz,.2,1.95,1.45);
      box(glass,-4.01,y,zz,.08,1.71,1.18);
      box(ivory,-3.96,y,zz,.11,1.78,.06);
      box(ivory,-3.96,y+.11,zz,.11,.07,1.2);
      box(ivory,-3.98,y-.96,zz,.47,.11,1.66);
    }
    for(let j=0;j<14;j++)box(j%2?ivory:0xc43323,-3.43,h+2.81,z-w/2+w*(j+.5)/14,
      1.65,.09,w/14,0,0,-.29);
    const x=-2.23,zz=z+w/2;
    b.place(pole,0x744731,x,h+1.77,zz,.24,3.36,.24);
    for(let j=0;j<9;j++)b.place(ball,[0x52672a,0x819b35,0x285d3b][j%3],x+r()*1.48-.8,h+3.26+r()*1.7,zz+r()*1.65-.8,1.6,1.73,1.52);
  }
  // Signal tower and a hand-built ladder fixed to the ledge.
  for(let i=0;i<6;i++)b.place(new T.CylinderGeometry(1.38-.103*i,1.5-.103*i,1.54,24),
    i%2?0xd84730:ivory,-1,h+.77+i*1.54,-L+5,1,1,1);
  for(const [y,w,d,col] of [[9.27,3,.28,metal],[10,1.7,1.35,0xffc673],[10.8,2.56,.32,metal]])
    b.place(pole,col,-1,h+y,-L+5,w,d,w);
  for(const s of [-1,1])box(0x984f2b,2,h/2-1,-15+s*.57,.14,h+4,.14,0,0,.13);
  for(let i=0;i<(h+3)/.38;i++)box(0xb67037,2-(i*.38-h/2-1)*.13,-2+i*.38,-15,.16,.13,1.24);
  // Waterline boulders and tufts break up the regular promenade.
  for(let i=0;i<330;i++){
    const z=-r()*L+2,s=.16+r()**3*1.38;
    b.place(ball,[0xaa8668,0x83746b,0xd0b697,0xb69166][i%4],.55+r()*1.69,-.05+Math.min(0,(z+14)*.054),z,
      1.3*s,s,s,.2*r(),r()*3,.3*r());
  }
  b.flush();return root;
}
