// Ordered endpoint compatibility. This deliberately screens only a proposed local blend,
// not timed choreography, contact, frame continuity of a moving support or momentum.
import {controller,bridge,describe} from './r6_motion.mjs';
import {examiner} from './r6_assess.mjs';
export function assessPairs(T,body,library){
 const rig=controller(T,body),examine=examiner(rig),ids=describe().map(v=>v.id);
 const status=new Map(library.list.map(row=>[row.id,row.status]));
 if(ids.some(id=>!status.has(id)))throw Error('Incomplete R6 library');
 const cache=new Map();
 function state(id,end){
  const sample=rig.sample(id,end);
  return JSON.stringify([sample.flight,...Object.values(rig.nodes).slice(1).flatMap(o=>[...o.position.toArray(),...o.quaternion.toArray()])]);
 }
 const starts=ids.map(id=>state(id,0)),ends=ids.map(id=>state(id,1));
 let clean=0,flagged=0,study=0;
 const steps=16;
 const rows=ids.map((from,i)=>ids.map((to,j)=>{
   const key=ends[i]+'|'+starts[j];
   if(!cache.has(key)){
    const apply=bridge(rig,from,to);
    let risk=false;
    for(let f=0;f<=steps;f++){
     const y=apply(f/steps),{hits,lowest}=examine();
     if(Math.abs(lowest-y)>1e-6)throw Error('Blend ground discrepancy');
     if(hits.length)risk=true;
    }
    cache.set(key,risk);
   }
   if(cache.get(key)){flagged++;return 'X'}
   if(status.get(from)==='study'||status.get(to)==='study'){study++;return 'S'}
   clean++;return '.';
 }).join(''));
 // Two separately screened edges through a neutral pose. A suggestion only.
 const alternatives=[];
 const rest=ids.indexOf('REST');
 for(const [i,row] of rows.entries()){
  for(let j=0;j<ids.length;j++)if(row[j]==='X'&&rest>=0&&row[rest]!=='X'&&rows[rest][j]!=='X')
    alternatives.push([ids[i],'REST',ids[j]]);
 }
 return {alternatives,version:'1.2',ids,rows,steps,distinct:cache.size,ordered:ids.length**2,clean,study,flagged,
   legend:{X:'Possible non-adjacent hull overlap. Reblock before use.',S:'No sampled overlap. Context required for a study.', '.':'No sampled overlap. Verify timing, support and clearance on the shot.'}};
}
export function pairStatus(index,from,to){
 const i=index.ids.indexOf(from),j=index.ids.indexOf(to);
 const symbol=index.rows[i]?.[j];
 if(!index.legend[symbol])throw Error('Missing R6 transition');
 return index.legend[symbol];
}
